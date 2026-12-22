import asyncio
import inspect
import json

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agent.runner import run_genie_turn
from app.database import SessionLocal, get_db
from app.models import (
    Conversation,
    ConversationMessage,
    Order,
    Restaurant,
    User,
    UserPreferenceMemory,
    UserProfile,
)
from app.security import ensure_owner, get_current_user
from app.services.context import build_soft_context, fetch_city_weather

router = APIRouter(prefix="/api/chat", tags=["chat"])
_bearer = HTTPBearer(auto_error=False)


async def _build_agent_context_inputs(db: Session, user_id: str) -> tuple[str | None, dict]:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    city = profile.city if profile else "Bengaluru"
    weather = await fetch_city_weather(city)
    soft_context = build_soft_context(city=city, weather=weather)

    memory_parts: list[str] = []
    if profile is None or profile.memory_enabled:
        prefs = db.scalars(
            select(UserPreferenceMemory)
            .where(UserPreferenceMemory.user_id == user_id)
            .order_by(UserPreferenceMemory.frequency.desc(), UserPreferenceMemory.updated_at.desc())
            .limit(10)
        ).all()
        if prefs:
            pref_str = ", ".join(f"{p.pref_type}={p.pref_value} (x{p.frequency})" for p in prefs)
            memory_parts.append(f"Saved preferences: {pref_str}")

        delivered_orders = db.scalars(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.user_id == user_id, Order.status == "DELIVERED")
            .order_by(Order.created_at.desc())
            .limit(5)
        ).all()
        if delivered_orders:
            order_strs = []
            for o in delivered_orders:
                rest = db.get(Restaurant, o.restaurant_id)
                rname = rest.name if rest else o.restaurant_id
                items_str = ", ".join(f"{i.quantity}x {i.dish_name}" for i in o.items)
                order_strs.append(f"{rname} [{items_str}] (INR {o.total_paise / 100:.0f})")
            memory_parts.append(f"Recent delivered orders: {'; '.join(order_strs)}")

    user_memory_summary = " | ".join(memory_parts) if memory_parts else None
    return user_memory_summary, soft_context


def _call_run_genie_turn(**kwargs):
    sig = inspect.signature(run_genie_turn)
    accepted = {k: v for k, v in kwargs.items() if k in sig.parameters}
    return run_genie_turn(**accepted)


class SendMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


def _serialize_conversation(conv: Conversation, include_messages: bool = False) -> dict:
    out = {
        "conversation_id": conv.id,
        "agent_state": conv.agent_state,
        "has_pending_confirmation": bool(conv.pending_confirmation_id),
        "has_pending_high_value_challenge": bool(conv.pending_high_value_challenge_id),
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
    }
    if include_messages:
        out["messages"] = [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_trace": list(m.tool_trace or []),
                "created_at": m.created_at.isoformat(),
            }
            for m in sorted(conv.messages, key=lambda x: (x.created_at, x.id))
        ]
    return out


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
def create_conversation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = Conversation(user_id=current_user.id, agent_state="BROWSING", context={})
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv, include_messages=False)


@router.get("/conversations")
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
    ).all()
    return [_serialize_conversation(c, include_messages=False) for c in rows]


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    ensure_owner(conv.user_id, current_user)
    return _serialize_conversation(conv, include_messages=True)


@router.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    payload: SendMessageRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
        .with_for_update()
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    ensure_owner(conv.user_id, current_user)

    history = [
        {"role": m.role, "content": m.content}
        for m in sorted(conv.messages, key=lambda x: (x.created_at, x.id))
    ]

    user_msg = ConversationMessage(
        conversation_id=conv.id,
        role="user",
        content=payload.message.strip(),
        tool_trace=[],
    )
    db.add(user_msg)
    db.flush()

    bearer_token = credentials.credentials if credentials else ""
    user_memory_summary, soft_context = await _build_agent_context_inputs(db, current_user.id)
    result = await _call_run_genie_turn(
        user_message=payload.message.strip(),
        bearer_token=bearer_token,
        agent_state=conv.agent_state,
        context=dict(conv.context or {}),
        pending_confirmation_id=conv.pending_confirmation_id,
        pending_high_value_challenge_id=conv.pending_high_value_challenge_id,
        history_messages=history,
        user_memory_summary=user_memory_summary,
        soft_context=soft_context,
    )

    conv.agent_state = result["agent_state"]
    conv.context = result["context"]
    conv.pending_confirmation_id = result["pending_confirmation_id"]
    conv.pending_high_value_challenge_id = result["pending_high_value_challenge_id"]

    asst_msg = ConversationMessage(
        conversation_id=conv.id,
        role="assistant",
        content=result["response"],
        tool_trace=result["tool_trace"],
    )
    db.add(asst_msg)
    db.commit()
    db.refresh(user_msg)
    db.refresh(asst_msg)

    return {
        "conversation_id": conv.id,
        "user_message_id": user_msg.id,
        "assistant_message_id": asst_msg.id,
        "response": asst_msg.content,
        "agent_state": conv.agent_state,
        "tool_trace": asst_msg.tool_trace,
        "recommendations": result["recommendations"],
        "cart_summary": result["cart_summary"],
        "confirmation_summary": result["confirmation_summary"],
        "order_result": result["order_result"],
        "token_usage": result.get("token_usage"),
        "error": result["error"],
    }


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/conversations/{conversation_id}/stream")
async def stream_message(
    conversation_id: str,
    payload: SendMessageRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    ensure_owner(conv.user_id, current_user)

    history = [
        {"role": m.role, "content": m.content}
        for m in sorted(conv.messages, key=lambda x: (x.created_at, x.id))
    ]
    user_text = payload.message.strip()
    bearer_token = credentials.credentials if credentials else ""
    initial_state = conv.agent_state
    initial_ctx = dict(conv.context or {})
    initial_conf = conv.pending_confirmation_id
    initial_challenge = conv.pending_high_value_challenge_id

    user_memory_summary, soft_context = await _build_agent_context_inputs(db, current_user.id)

    user_msg = ConversationMessage(
        conversation_id=conv.id,
        role="user",
        content=user_text,
        tool_trace=[],
    )
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)
    user_msg_id = user_msg.id

    async def event_gen():
        yield _sse("message_start", {"conversation_id": conversation_id, "user_message_id": user_msg_id})
        queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()
        emitted_events: set[str] = set()

        async def on_event(ev_name: str, ev_data: dict) -> None:
            emitted_events.add(ev_name)
            await queue.put((ev_name, ev_data))

        async def _run_task():
            try:
                return await _call_run_genie_turn(
                    user_message=user_text,
                    bearer_token=bearer_token,
                    agent_state=initial_state,
                    context=initial_ctx,
                    pending_confirmation_id=initial_conf,
                    pending_high_value_challenge_id=initial_challenge,
                    history_messages=history,
                    user_memory_summary=user_memory_summary,
                    soft_context=soft_context,
                    event_callback=on_event,
                )
            finally:
                await queue.put(None)

        task = asyncio.create_task(_run_task())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                ev_name, ev_data = item
                yield _sse(ev_name, ev_data)

            result = await task

            # Compatibility fallback if a test mock replaced run_genie_turn without calling on_event
            if "tool_end" not in emitted_events:
                for trace in result.get("tool_trace", []):
                    yield _sse("tool_end", trace)
            if "recommendations" not in emitted_events and result.get("recommendations"):
                yield _sse("recommendations", {"recommendations": result["recommendations"]})
            if "cart_update" not in emitted_events and result.get("cart_summary") is not None:
                yield _sse("cart_update", {"cart": result["cart_summary"]})
            if (
                "confirmation_required" not in emitted_events
                and "high_value_confirmation_required" not in emitted_events
                and result.get("confirmation_summary")
            ):
                ev = (
                    "high_value_confirmation_required"
                    if result["confirmation_summary"].get("requires_additional_confirmation")
                    else "confirmation_required"
                )
                yield _sse(ev, result["confirmation_summary"])
            if "order_placed" not in emitted_events and result.get("order_result"):
                yield _sse("order_placed", result["order_result"])

            text = result.get("response", "")
            if "text_delta" not in emitted_events and text:
                yield _sse("text_delta", {"delta": text})

            s_db = SessionLocal()
            try:
                c = s_db.get(Conversation, conversation_id)
                if c is not None:
                    c.agent_state = result["agent_state"]
                    c.context = result["context"]
                    c.pending_confirmation_id = result["pending_confirmation_id"]
                    c.pending_high_value_challenge_id = result["pending_high_value_challenge_id"]
                asst = ConversationMessage(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=text,
                    tool_trace=result.get("tool_trace", []),
                )
                s_db.add(asst)
                s_db.commit()
                s_db.refresh(asst)
                asst_id = asst.id
            finally:
                s_db.close()

            yield _sse(
                "message_end",
                {
                    "assistant_message_id": asst_id,
                    "agent_state": result["agent_state"],
                    "token_usage": result.get("token_usage"),
                    "error": result.get("error"),
                },
            )
        except asyncio.CancelledError:
            task.cancel()
            raise
        except Exception as exc:
            if not task.done():
                task.cancel()
            yield _sse("error", {"code": "STREAM_ERROR", "message": str(exc)})

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
