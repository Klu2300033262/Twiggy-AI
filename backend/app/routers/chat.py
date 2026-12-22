from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agent.runner import run_genie_turn
from app.database import get_db
from app.models import Conversation, ConversationMessage, User
from app.security import ensure_owner, get_current_user

router = APIRouter(prefix="/api/chat", tags=["chat"])
_bearer = HTTPBearer(auto_error=False)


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
    result = await run_genie_turn(
        user_message=payload.message.strip(),
        bearer_token=bearer_token,
        agent_state=conv.agent_state,
        context=dict(conv.context or {}),
        pending_confirmation_id=conv.pending_confirmation_id,
        pending_high_value_challenge_id=conv.pending_high_value_challenge_id,
        history_messages=history,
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
        "error": result["error"],
    }
