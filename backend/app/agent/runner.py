"""Real Gemini + live MCP agent turn runner for Twiggy Genie.

Execution path:
  Chat API -> Genie runner -> Gemini (tool calling) -> MCP Streamable HTTP client -> /mcp -> PostgreSQL

Security invariants:
- Never imports commerce service functions directly.
- Never exposes bearer tokens, confirmation IDs, or challenge IDs to Gemini.
- `place_order` is NEVER exposed as a free LLM tool; it is only invoked by the
  deterministic explicit-consent gate in `safety.py` after a subsequent affirmative user message.
"""

from __future__ import annotations

import json
import re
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


async def run_genie_turn(
    user_message: str,
    bearer_token: str,
    agent_state: str,
    context: dict[str, Any],
    pending_confirmation_id: str | None,
    pending_high_value_challenge_id: str | None,
    history_messages: list[dict[str, str]],
) -> dict[str, Any]:
    tool_traces: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = context.get("last_recommendations", [])
    cart_summary: dict[str, Any] | None = None
    confirmation_summary: dict[str, Any] | None = None
    order_result: dict[str, Any] | None = None
    new_context = dict(context)
    new_state = agent_state
    new_conf_id = pending_confirmation_id
    new_challenge_id = pending_high_value_challenge_id
    previewed_this_turn = False

    # Persist stricter active conversation budget (cannot be weakened by LLM)
    extracted_budget = _extract_budget_inr(user_message)
    active_budget_inr: float | None = new_context.get("active_budget_inr")
    if extracted_budget is not None:
        if active_budget_inr is None or extracted_budget < active_budget_inr:
            active_budget_inr = extracted_budget
            new_context["active_budget_inr"] = active_budget_inr

    # ------------------------------------------------------------------
    # 1. Deterministic explicit-consent gate for `place_order`
    # ------------------------------------------------------------------
    if can_execute_place_order(user_message, agent_state, previewed_this_turn=False):
        if not new_conf_id:
            return {
                "response": "I don't have an active order preview. Please ask to place your order again so I can generate a fresh preview.",
                "agent_state": STATE_BROWSING,
                "context": new_context,
                "pending_confirmation_id": None,
                "pending_high_value_challenge_id": None,
                "tool_trace": tool_traces,
                "recommendations": recommendations,
                "cart_summary": cart_summary,
                "confirmation_summary": None,
                "order_result": None,
                "error": "CONFIRMATION_REQUIRED",
            }

        args: dict[str, Any] = {"confirmation_id": new_conf_id}
        if agent_state == STATE_AWAITING_HIGH_VALUE_CONFIRMATION and new_challenge_id:
            args["high_value_challenge_id"] = new_challenge_id

        payload, trace = await call_mcp_tool("place_order", args, bearer_token)
        tool_traces.append(trace)

        if payload.get("ok"):
            data = payload.get("data") or {}
            if data.get("status") == "HIGH_VALUE_CONFIRMATION_REQUIRED":
                new_challenge_id = data.get("high_value_challenge_id")
                new_state = STATE_AWAITING_HIGH_VALUE_CONFIRMATION
                confirmation_summary = {
                    "requires_additional_confirmation": True,
                    "total_inr": data.get("total_inr"),
                }
                return {
                    "response": (
                        f"This order totals **INR {data.get('total_inr')}**, which exceeds INR 2,000. "
                        "Please reply explicitly again (e.g. \"Yes, confirm the high-value order\") "
                        "to authorize this simulated order."
                    ),
                    "agent_state": new_state,
                    "context": new_context,
                    "pending_confirmation_id": new_conf_id,
                    "pending_high_value_challenge_id": new_challenge_id,
                    "tool_trace": tool_traces,
                    "recommendations": recommendations,
                    "cart_summary": cart_summary,
                    "confirmation_summary": confirmation_summary,
                    "order_result": None,
                    "error": None,
                }

            order_result = data
            new_context["last_order_id"] = data.get("order_id")
            return {
                "response": (
                    f"Order placed (simulated)! Order ID: `{data.get('order_id')}` "
                    f"| Status: **{data.get('status')}** | Total: **INR {data.get('total_inr')}** "
                    f"| Estimated delivery: **{data.get('eta_minutes')} min**. "
                    "No real payment was processed."
                ),
                "agent_state": STATE_ORDER_PLACED,
                "context": new_context,
                "pending_confirmation_id": None,
                "pending_high_value_challenge_id": None,
                "tool_trace": tool_traces,
                "recommendations": recommendations,
                "cart_summary": {"items": [], "total_quantity": 0, "total_inr": 0},
                "confirmation_summary": None,
                "order_result": order_result,
                "error": None,
            }

        err = payload.get("error") or {}
        return {
            "response": f"Could not place the order: {err.get('message', 'Please preview your order again.')}",
            "agent_state": STATE_BROWSING,
            "context": new_context,
            "pending_confirmation_id": None,
            "pending_high_value_challenge_id": None,
            "tool_trace": tool_traces,
            "recommendations": recommendations,
            "cart_summary": cart_summary,
            "confirmation_summary": None,
            "order_result": None,
            "error": err.get("code"),
        }

    # ------------------------------------------------------------------
    # 2. Gemini tool-calling turn (all safe/read/preview MCP tools)
    # ------------------------------------------------------------------
    if not settings.gemini_api_key:
        return {
            "response": "GEMINI_API_KEY is not configured in local .env.",
            "agent_state": new_state,
            "context": new_context,
            "pending_confirmation_id": new_conf_id,
            "pending_high_value_challenge_id": new_challenge_id,
            "tool_trace": tool_traces,
            "recommendations": recommendations,
            "cart_summary": cart_summary,
            "confirmation_summary": confirmation_summary,
            "order_result": order_result,
            "error": "GEMINI_API_KEY_MISSING",
        }

    # Define thin LangChain tool schemas that invoke MCP over HTTP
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
        payload, trace = await call_mcp_tool("search_restaurants", args, bearer_token)
        tool_traces.append(trace)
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
        return json.dumps(payload)

    @tool
    async def get_menu(restaurant_id: str) -> str:
        """Get the menu for a specific restaurant_id."""
        payload, trace = await call_mcp_tool("get_menu", {"restaurant_id": restaurant_id}, bearer_token)
        tool_traces.append(trace)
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
        payload, trace = await call_mcp_tool("add_to_cart", args, bearer_token)
        tool_traces.append(trace)
        if payload.get("ok"):
            cart_summary = payload.get("data")
            new_state = STATE_CART_READY if (cart_summary or {}).get("total_quantity", 0) > 0 else STATE_BROWSING
            # Any cart change invalidates pending confirmation state
            new_conf_id = None
            new_challenge_id = None
        return json.dumps(payload)

    @tool
    async def view_cart() -> str:
        """View the authenticated user's active cart."""
        nonlocal cart_summary
        payload, trace = await call_mcp_tool("view_cart", {}, bearer_token)
        tool_traces.append(trace)
        if payload.get("ok"):
            cart_summary = payload.get("data")
        return json.dumps(payload)

    @tool
    async def preview_order() -> str:
        """Preview the order before placement. Does NOT place the order."""
        nonlocal confirmation_summary, new_state, new_conf_id, new_challenge_id, previewed_this_turn
        payload, trace = await call_mcp_tool("preview_order", {}, bearer_token)
        tool_traces.append(trace)
        if payload.get("ok"):
            data = payload.get("data") or {}
            new_conf_id = data.get("confirmation_id")
            new_challenge_id = None
            new_state = STATE_AWAITING_CONFIRMATION
            previewed_this_turn = True
            safe_preview = {k: v for k, v in data.items() if k != "confirmation_id"}
            confirmation_summary = {
                "restaurant_name": data.get("restaurant_name"),
                "items": data.get("items", []),
                "total_inr": data.get("total_inr"),
                "delivery_eta_minutes": data.get("delivery_eta_minutes"),
                "requires_additional_confirmation": data.get("requires_additional_confirmation", False),
            }
            return json.dumps({"ok": True, "data": safe_preview})
        return json.dumps(payload)

    @tool
    async def track_order(order_id: str | None = None) -> str:
        """Track the latest order or a specific order_id."""
        nonlocal order_result
        oid = order_id or new_context.get("last_order_id")
        if not oid:
            return json.dumps({"ok": False, "error": {"code": "ORDER_NOT_FOUND", "message": "No order ID found in this conversation."}})
        payload, trace = await call_mcp_tool("track_order", {"order_id": oid}, bearer_token)
        tool_traces.append(trace)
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
        payload, trace = await call_mcp_tool("cancel_order", args, bearer_token)
        tool_traces.append(trace)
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
        ai_msg = await llm.ainvoke(lc_messages)
        lc_messages.append(ai_msg)
        if not ai_msg.tool_calls:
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

    return {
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
        "error": None,
    }
