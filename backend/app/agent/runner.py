"""Real Gemini + live MCP agent turn runner for Twiggy Genie.

Execution path:
  Chat API -> LangGraph (genie_graph) -> Gemini (tool calling / streaming) -> MCP Streamable HTTP client -> /mcp -> PostgreSQL

Security invariants:
- Never imports commerce service functions directly.
- Never exposes bearer tokens, confirmation IDs, or challenge IDs to Gemini.
- `place_order` is NEVER exposed as a free LLM tool; it is only invoked by the
  deterministic explicit-consent gate in `safety.py` after a subsequent affirmative user message.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

_BUDGET_RE = re.compile(
    r"(?:under|below|within|max(?:imum)?|budget(?:\s+of)?|at\s+most|less\s+than)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)


def _extract_budget_inr(message: str) -> float | None:
    m = _BUDGET_RE.search(message)
    if not m:
        return None
    val = float(m.group(1))
    return val if val > 0 else None


from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

from app.agent.mcp_client import call_mcp_tool
from app.agent.prompts import GENIE_SYSTEM_PROMPT
from app.agent.safety import (
    STATE_AWAITING_CONFIRMATION,
    STATE_AWAITING_HIGH_VALUE_CONFIRMATION,
    STATE_BROWSING,
    STATE_CART_READY,
    STATE_ORDER_PLACED,
    can_execute_place_order,
)
from app.config import settings


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(p for p in parts if p).strip()
    return str(content or "")


def _merge_usage(usage_acc: dict[str, Any], msg: Any) -> None:
    meta = getattr(msg, "usage_metadata", None)
    if not isinstance(meta, dict):
        return
    usage_acc["model_calls"] += 1
    usage_acc["input_tokens"] += int(meta.get("input_tokens") or 0)
    usage_acc["output_tokens"] += int(meta.get("output_tokens") or 0)
    usage_acc["total_tokens"] += int(meta.get("total_tokens") or 0)


async def _emit(
    cb: Callable[[str, dict[str, Any]], Awaitable[None]] | None,
    event: str,
    data: dict[str, Any],
) -> None:
    if cb is not None:
        await cb(event, data)


async def execute_confirm_order_node(state: dict[str, Any]) -> dict[str, Any]:
    """Deterministic explicit-consent gate node for `place_order`."""
    user_message = state["user_message"]
    bearer_token = state["bearer_token"]
    agent_state = state["agent_state"]
    new_context = dict(state.get("context") or {})
    new_conf_id = state.get("pending_confirmation_id")
    new_challenge_id = state.get("pending_high_value_challenge_id")
    cb = state.get("event_callback")
    tool_traces: list[dict[str, Any]] = list(state.get("tool_trace") or [])
    recommendations: list[dict[str, Any]] = list(state.get("recommendations") or [])
    token_usage = dict(
        state.get("token_usage")
        or {"model": settings.gemini_model, "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    )

    if not new_conf_id:
        msg = "I don't have an active order preview. Please ask to place your order again so I can generate a fresh preview."
        await _emit(cb, "text_delta", {"delta": msg})
        return {
            **state,
            "response": msg,
            "agent_state": STATE_BROWSING,
            "context": new_context,
            "pending_confirmation_id": None,
            "pending_high_value_challenge_id": None,
            "tool_trace": tool_traces,
            "recommendations": recommendations,
            "cart_summary": None,
            "confirmation_summary": None,
            "order_result": None,
            "token_usage": token_usage,
            "error": "CONFIRMATION_REQUIRED",
        }

    args: dict[str, Any] = {"confirmation_id": new_conf_id}
    if agent_state == STATE_AWAITING_HIGH_VALUE_CONFIRMATION and new_challenge_id:
        args["high_value_challenge_id"] = new_challenge_id

    await _emit(cb, "tool_start", {"tool": "place_order", "args": {"has_confirmation": True}})
    payload, trace = await call_mcp_tool("place_order", args, bearer_token)
    tool_traces.append(trace)
    await _emit(cb, "tool_end", trace)

    if payload.get("ok"):
        data = payload.get("data") or {}
        if data.get("status") == "HIGH_VALUE_CONFIRMATION_REQUIRED":
            new_challenge_id = data.get("high_value_challenge_id")
            confirmation_summary = {
                "requires_additional_confirmation": True,
                "total_inr": data.get("total_inr"),
            }
            msg = (
                f"This order totals **INR {data.get('total_inr')}**, which exceeds INR 2,000. "
                "Please reply explicitly again (e.g. \"Yes, confirm the high-value order\") "
                "to authorize this simulated order."
            )
            await _emit(cb, "high_value_confirmation_required", confirmation_summary)
            await _emit(cb, "text_delta", {"delta": msg})
            return {
                **state,
                "response": msg,
                "agent_state": STATE_AWAITING_HIGH_VALUE_CONFIRMATION,
                "context": new_context,
                "pending_confirmation_id": new_conf_id,
                "pending_high_value_challenge_id": new_challenge_id,
                "tool_trace": tool_traces,
                "recommendations": recommendations,
                "cart_summary": None,
                "confirmation_summary": confirmation_summary,
                "order_result": None,
                "token_usage": token_usage,
                "error": None,
            }

        new_context["last_order_id"] = data.get("order_id")
        cart_summary = {"items": [], "total_quantity": 0, "total_inr": 0}
        msg = (
            f"Order placed (simulated)! Order ID: `{data.get('order_id')}` "
            f"| Status: **{data.get('status')}** | Total: **INR {data.get('total_inr')}** "
            f"| Estimated delivery: **{data.get('eta_minutes')} min**. "
            "No real payment was processed."
        )
        await _emit(cb, "order_placed", data)
        await _emit(cb, "cart_update", {"cart": cart_summary})
        await _emit(cb, "text_delta", {"delta": msg})
        return {
            **state,
            "response": msg,
            "agent_state": STATE_ORDER_PLACED,
            "context": new_context,
            "pending_confirmation_id": None,
            "pending_high_value_challenge_id": None,
            "tool_trace": tool_traces,
            "recommendations": recommendations,
            "cart_summary": cart_summary,
            "confirmation_summary": None,
            "order_result": data,
            "token_usage": token_usage,
            "error": None,
        }

    err = payload.get("error") or {}
    msg = f"Could not place the order: {err.get('message', 'Please preview your order again.')}"
    await _emit(cb, "text_delta", {"delta": msg})
    return {
        **state,
        "response": msg,
        "agent_state": STATE_BROWSING,
        "context": new_context,
        "pending_confirmation_id": None,
        "pending_high_value_challenge_id": None,
        "tool_trace": tool_traces,
        "recommendations": recommendations,
        "cart_summary": None,
        "confirmation_summary": None,
        "order_result": None,
        "token_usage": token_usage,
        "error": err.get("code"),
    }


async def execute_llm_turn_node(state: dict[str, Any]) -> dict[str, Any]:
    """Gemini tool-calling / streaming turn node executing real MCP tools."""
    user_message = state["user_message"]
    bearer_token = state["bearer_token"]
    new_state = state["agent_state"]
    new_context = dict(state.get("context") or {})
    new_conf_id = state.get("pending_confirmation_id")
    new_challenge_id = state.get("pending_high_value_challenge_id")
    history_messages = list(state.get("history_messages") or [])
    user_memory_summary = state.get("user_memory_summary")
    soft_context = state.get("soft_context")
    cb = state.get("event_callback")

    tool_traces: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = list(new_context.get("last_recommendations", []))
    cart_summary: dict[str, Any] | None = None
    confirmation_summary: dict[str, Any] | None = None
    order_result: dict[str, Any] | None = None
    active_budget_inr: float | None = new_context.get("active_budget_inr")
    token_usage: dict[str, Any] = {
        "model": settings.gemini_model,
        "model_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
    }

    if not settings.gemini_api_key:
        msg = "GEMINI_API_KEY is not configured in local .env."
        await _emit(cb, "text_delta", {"delta": msg})
        return {
            **state,
            "response": msg,
            "agent_state": new_state,
            "context": new_context,
            "pending_confirmation_id": new_conf_id,
            "pending_high_value_challenge_id": new_challenge_id,
            "tool_trace": tool_traces,
            "recommendations": recommendations,
            "cart_summary": cart_summary,
            "confirmation_summary": confirmation_summary,
            "order_result": order_result,
            "token_usage": token_usage,
            "error": "GEMINI_API_KEY_MISSING",
        }

    @tool
    async def search_restaurants(
        query: str | None = None,
        cuisine: str | None = None,
        max_price: float | None = None,
        min_spice: int | None = None,
        max_spice: int | None = None,
        max_eta: int | None = None,
        jain_only: bool = False,
        page_size: int = 5,
    ) -> str:
        """Search restaurants and eligible dishes matching user constraints."""
        nonlocal recommendations
        args: dict[str, Any] = {"jain_only": jain_only, "page_size": page_size}
        if query is not None:
            args["query"] = query
        if cuisine is not None:
            args["cuisine"] = cuisine
        if max_price is not None:
            args["max_price"] = max_price
        if min_spice is not None:
            args["min_spice"] = min_spice
        if max_spice is not None:
            args["max_spice"] = max_spice
        if max_eta is not None:
            args["max_eta"] = max_eta
        await _emit(cb, "tool_start", {"tool": "search_restaurants", "args": args})
        payload, trace = await call_mcp_tool("search_restaurants", args, bearer_token)
        tool_traces.append(trace)
        await _emit(cb, "tool_end", trace)
        if payload.get("ok"):
            recs = []
            for r in (payload.get("data") or {}).get("restaurants", [])[:5]:
                for d in r.get("dishes", [])[:3]:
                    recs.append(
                        {
                            "restaurant_id": r["id"],
                            "restaurant_name": r["name"],
                            "dish_id": d["id"],
                            "dish_name": d["name"],
                            "price_inr": d["price_inr"],
                            "eta_minutes": d["delivery_eta_minutes"],
                            "veg_type": d["veg_type"],
                            "spice_level": d["spice_level"],
                        }
                    )
            recommendations = recs
            new_context["last_recommendations"] = recs
            if recs:
                await _emit(cb, "recommendations", {"recommendations": recs})
        return json.dumps(payload)

    @tool
    async def get_menu(restaurant_id: str) -> str:
        """Get the menu for a specific restaurant_id."""
        await _emit(cb, "tool_start", {"tool": "get_menu", "args": {"restaurant_id": restaurant_id}})
        payload, trace = await call_mcp_tool("get_menu", {"restaurant_id": restaurant_id}, bearer_token)
        tool_traces.append(trace)
        await _emit(cb, "tool_end", trace)
        return json.dumps(payload)

    @tool
    async def add_to_cart(
        dish_id: str = "",
        quantity: int = 1,
        operation: str = "add",
        cart_item_id: str | None = None,
    ) -> str:
        """Add, set_quantity, remove, or clear items in the user's cart."""
        nonlocal cart_summary, new_state, new_conf_id, new_challenge_id
        args: dict[str, Any] = {"dish_id": dish_id, "quantity": quantity, "operation": operation}
        if cart_item_id:
            args["cart_item_id"] = cart_item_id
        if active_budget_inr is not None and operation in {"add", "set_quantity"}:
            args["session_budget"] = active_budget_inr
        await _emit(cb, "tool_start", {"tool": "add_to_cart", "args": args})
        payload, trace = await call_mcp_tool("add_to_cart", args, bearer_token)
        tool_traces.append(trace)
        await _emit(cb, "tool_end", trace)
        if payload.get("ok"):
            cart_summary = payload.get("data")
            new_state = STATE_CART_READY if (cart_summary or {}).get("total_quantity", 0) > 0 else STATE_BROWSING
            new_conf_id = None
            new_challenge_id = None
            await _emit(cb, "cart_update", {"cart": cart_summary})
        return json.dumps(payload)

    @tool
    async def view_cart() -> str:
        """View the authenticated user's active cart."""
        nonlocal cart_summary
        await _emit(cb, "tool_start", {"tool": "view_cart", "args": {}})
        payload, trace = await call_mcp_tool("view_cart", {}, bearer_token)
        tool_traces.append(trace)
        await _emit(cb, "tool_end", trace)
        if payload.get("ok"):
            cart_summary = payload.get("data")
            await _emit(cb, "cart_update", {"cart": cart_summary})
        return json.dumps(payload)

    @tool
    async def preview_order() -> str:
        """Preview the order before placement. Does NOT place the order."""
        nonlocal confirmation_summary, new_state, new_conf_id, new_challenge_id
        await _emit(cb, "tool_start", {"tool": "preview_order", "args": {}})
        payload, trace = await call_mcp_tool("preview_order", {}, bearer_token)
        tool_traces.append(trace)
        await _emit(cb, "tool_end", trace)
        if payload.get("ok"):
            data = payload.get("data") or {}
            new_conf_id = data.get("confirmation_id")
            new_challenge_id = None
            new_state = STATE_AWAITING_CONFIRMATION
            safe_preview = {k: v for k, v in data.items() if k != "confirmation_id"}
            confirmation_summary = {
                "restaurant_name": data.get("restaurant_name"),
                "items": data.get("items", []),
                "total_inr": data.get("total_inr"),
                "delivery_eta_minutes": data.get("delivery_eta_minutes"),
                "requires_additional_confirmation": data.get("requires_additional_confirmation", False),
            }
            ev = (
                "high_value_confirmation_required"
                if confirmation_summary.get("requires_additional_confirmation")
                else "confirmation_required"
            )
            await _emit(cb, ev, confirmation_summary)
            return json.dumps({"ok": True, "data": safe_preview})
        return json.dumps(payload)

    @tool
    async def track_order(order_id: str | None = None) -> str:
        """Track the latest order or a specific order_id."""
        nonlocal order_result
        oid = order_id or new_context.get("last_order_id")
        if not oid:
            return json.dumps({"ok": False, "error": {"code": "ORDER_NOT_FOUND", "message": "No order ID found in this conversation."}})
        await _emit(cb, "tool_start", {"tool": "track_order", "args": {"order_id": oid}})
        payload, trace = await call_mcp_tool("track_order", {"order_id": oid}, bearer_token)
        tool_traces.append(trace)
        await _emit(cb, "tool_end", trace)
        if payload.get("ok"):
            order_result = payload.get("data")
        return json.dumps(payload)

    @tool
    async def cancel_order(order_id: str | None = None, reason: str | None = None) -> str:
        """Cancel the latest order or a specific order_id if eligible."""
        nonlocal order_result
        oid = order_id or new_context.get("last_order_id")
        if not oid:
            return json.dumps({"ok": False, "error": {"code": "ORDER_NOT_FOUND", "message": "No order ID found in this conversation."}})
        args: dict[str, Any] = {"order_id": oid}
        if reason:
            args["reason"] = reason
        await _emit(cb, "tool_start", {"tool": "cancel_order", "args": args})
        payload, trace = await call_mcp_tool("cancel_order", args, bearer_token)
        tool_traces.append(trace)
        await _emit(cb, "tool_end", trace)
        if payload.get("ok"):
            order_result = payload.get("data")
        return json.dumps(payload)

    tools = [search_restaurants, get_menu, add_to_cart, view_cart, preview_order, track_order, cancel_order]
    tool_map = {t.name: t for t in tools}

    llm = ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
    ).bind_tools(tools)

    lc_messages: list[Any] = [SystemMessage(content=GENIE_SYSTEM_PROMPT)]
    if soft_context:
        lc_messages.append(
            SystemMessage(
                content=(
                    f"Advisory context (Asia/Kolkata time & optional weather — NEVER overrides diet, allergens, budget, or ETA): "
                    f"{json.dumps(soft_context)}"
                )
            )
        )
    if user_memory_summary:
        lc_messages.append(
            SystemMessage(
                content=(
                    f"User preference memory & past delivered orders (historical reference only; revalidate via MCP tools): "
                    f"{user_memory_summary}"
                )
            )
        )
    if new_context.get("last_recommendations"):
        lc_messages.append(
            SystemMessage(
                content=f"Previous recommendations (use exact dish_id/restaurant_id): {json.dumps(new_context['last_recommendations'][:5])}"
            )
        )
    if new_context.get("last_order_id"):
        lc_messages.append(SystemMessage(content=f"Latest order_id: {new_context['last_order_id']}"))
    if active_budget_inr is not None:
        lc_messages.append(
            SystemMessage(
                content=(
                    f"MANDATORY ACTIVE CONVERSATION BUDGET: INR {active_budget_inr:.2f}. "
                    "Do NOT add or update cart items that push the cart total above this budget."
                )
            )
        )
    for hm in history_messages[-8:]:
        if hm["role"] == "user":
            lc_messages.append(HumanMessage(content=hm["content"]))
        elif hm["role"] == "assistant":
            lc_messages.append(AIMessage(content=hm["content"]))
    lc_messages.append(HumanMessage(content=user_message))

    final_text = ""
    for _ in range(settings.agent_max_tool_calls):
        if cb is not None:
            agg_chunk = None
            streamed_parts: list[str] = []
            async for chunk in llm.astream(lc_messages):
                agg_chunk = chunk if agg_chunk is None else agg_chunk + chunk
                delta = _extract_text(chunk.content)
                if delta:
                    streamed_parts.append(delta)
                    await _emit(cb, "text_delta", {"delta": delta})
            ai_msg = agg_chunk if agg_chunk is not None else AIMessage(content="")
        else:
            ai_msg = await llm.ainvoke(lc_messages)

        _merge_usage(token_usage, ai_msg)
        lc_messages.append(ai_msg)

        if not getattr(ai_msg, "tool_calls", None):
            final_text = _extract_text(ai_msg.content)
            break

        for tc in ai_msg.tool_calls:
            fn = tool_map.get(tc["name"])
            if fn is None:
                result_str = json.dumps({"ok": False, "error": {"code": "UNKNOWN_TOOL", "message": f"Tool {tc['name']} not available."}})
            else:
                result_str = await fn.ainvoke(tc["args"])
            lc_messages.append(ToolMessage(content=result_str, tool_call_id=tc["id"]))

    if not final_text:
        final_text = "I've updated your request. Let me know how you'd like to proceed."
        await _emit(cb, "text_delta", {"delta": final_text})

    return {
        **state,
        "response": final_text,
        "agent_state": new_state,
        "context": new_context,
        "pending_confirmation_id": new_conf_id,
        "pending_high_value_challenge_id": new_challenge_id,
        "tool_trace": tool_traces,
        "recommendations": recommendations,
        "cart_summary": cart_summary,
        "confirmation_summary": confirmation_summary,
        "order_result": order_result,
        "token_usage": token_usage,
        "error": None,
    }


async def run_genie_turn(
    user_message: str,
    bearer_token: str,
    agent_state: str,
    context: dict[str, Any],
    pending_confirmation_id: str | None,
    pending_high_value_challenge_id: str | None,
    history_messages: list[dict[str, str]],
    user_memory_summary: str | None = None,
    soft_context: dict[str, Any] | None = None,
    event_callback: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    from app.agent.graph import genie_graph

    new_context = dict(context)
    extracted_budget = _extract_budget_inr(user_message)
    active_budget_inr: float | None = new_context.get("active_budget_inr")
    if extracted_budget is not None:
        if active_budget_inr is None or extracted_budget < active_budget_inr:
            active_budget_inr = extracted_budget
            new_context["active_budget_inr"] = active_budget_inr

    initial_state: dict[str, Any] = {
        "user_message": user_message,
        "bearer_token": bearer_token,
        "agent_state": agent_state,
        "context": new_context,
        "pending_confirmation_id": pending_confirmation_id,
        "pending_high_value_challenge_id": pending_high_value_challenge_id,
        "history_messages": history_messages,
        "user_memory_summary": user_memory_summary,
        "soft_context": soft_context,
        "event_callback": event_callback,
        "tool_trace": [],
        "recommendations": list(new_context.get("last_recommendations", [])),
    }

    final_state = await genie_graph.ainvoke(initial_state)
    return {
        "response": final_state.get("response", ""),
        "agent_state": final_state.get("agent_state", agent_state),
        "context": final_state.get("context", new_context),
        "pending_confirmation_id": final_state.get("pending_confirmation_id"),
        "pending_high_value_challenge_id": final_state.get("pending_high_value_challenge_id"),
        "tool_trace": final_state.get("tool_trace", []),
        "recommendations": final_state.get("recommendations", []),
        "cart_summary": final_state.get("cart_summary"),
        "confirmation_summary": final_state.get("confirmation_summary"),
        "order_result": final_state.get("order_result"),
        "token_usage": final_state.get("token_usage")
        or {"model": settings.gemini_model, "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        "error": final_state.get("error"),
    }
