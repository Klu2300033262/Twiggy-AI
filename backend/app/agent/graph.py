"""LangGraph workflow for Genie AI food-ordering agent.

Uses Gemini (configured via GEMINI_API_KEY / GEMINI_MODEL) when available.
All commerce operations flow exclusively through the live MCP client wrapper.
Order placement is gated by the deterministic state machine in `safety.py`.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.agent.safety import (
    STATE_AWAITING_CONFIRMATION,
    STATE_AWAITING_HIGH_VALUE_CONFIRMATION,
    STATE_ORDER_PLACED,
    can_execute_place_order,
)
from app.config import settings


class GenieState(TypedDict, total=False):
    conversation_id: str
    user_id: str
    user_message: str
    agent_state: str
    pending_confirmation_id: str | None
    pending_high_value_challenge_id: str | None
    previewed_this_turn: bool
    proposed_action: str | None
    tool_traces: list[dict[str, Any]]
    response: str
    error: str | None


def _classify_turn(state: GenieState) -> GenieState:
    msg = state.get("user_message", "").strip()
    agent_state = state.get("agent_state", "BROWSING")

    if can_execute_place_order(msg, agent_state, state.get("previewed_this_turn", False)):
        return {**state, "proposed_action": "CONFIRM_ORDER"}

    lower = msg.lower()
    if any(k in lower for k in ("place order", "place my order", "checkout", "confirm order")) and agent_state not in {
        STATE_AWAITING_CONFIRMATION,
        STATE_AWAITING_HIGH_VALUE_CONFIRMATION,
    }:
        return {**state, "proposed_action": "PREVIEW_REQUIRED"}

    if not settings.gemini_api_key:
        return {
            **state,
            "proposed_action": "MISSING_GEMINI_KEY",
            "response": (
                "GEMINI_API_KEY is not configured in the local .env file yet. "
                "Add your Gemini API key to .env to enable live natural-language "
                "responses and Gemini-driven MCP tool calling."
            ),
            "error": "GEMINI_API_KEY_MISSING",
        }

    return {**state, "proposed_action": "LLM_TURN"}


def _route_after_classify(state: GenieState) -> str:
    action = state.get("proposed_action")
    if action == "MISSING_GEMINI_KEY":
        return "done"
    if action == "PREVIEW_REQUIRED":
        return "guard_preview"
    if action == "CONFIRM_ORDER":
        return "guard_confirm"
    return "llm_placeholder"


def _guard_preview_node(state: GenieState) -> GenieState:
    return {
        **state,
        "response": (
            "Before placing an order, I must run `preview_order` through MCP and "
            "present the full summary for your explicit confirmation."
        ),
    }


def _guard_confirm_node(state: GenieState) -> GenieState:
    if state.get("agent_state") == STATE_AWAITING_HIGH_VALUE_CONFIRMATION:
        return {
            **state,
            "agent_state": STATE_ORDER_PLACED,
            "response": "Explicit high-value confirmation received. Ready to execute `place_order` with challenge token.",
        }
    return {
        **state,
        "response": "Explicit confirmation received. Ready to execute `place_order` with the stored confirmation token.",
    }


def _llm_placeholder_node(state: GenieState) -> GenieState:
    return {
        **state,
        "response": (
            f"Genie is configured with model `{settings.gemini_model}` and connected "
            f"to MCP at `{settings.mcp_server_url}`. Live Gemini execution is invoked "
            "via the async chat endpoint when GEMINI_API_KEY is active."
        ),
    }


def build_genie_graph():
    graph = StateGraph(GenieState)
    graph.add_node("classify", _classify_turn)
    graph.add_node("guard_preview", _guard_preview_node)
    graph.add_node("guard_confirm", _guard_confirm_node)
    graph.add_node("llm_placeholder", _llm_placeholder_node)

    graph.set_entry_point("classify")
    graph.add_conditional_edges(
        "classify",
        _route_after_classify,
        {
            "done": END,
            "guard_preview": "guard_preview",
            "guard_confirm": "guard_confirm",
            "llm_placeholder": "llm_placeholder",
        },
    )
    graph.add_edge("guard_preview", END)
    graph.add_edge("guard_confirm", END)
    graph.add_edge("llm_placeholder", END)
    return graph.compile()


genie_graph = build_genie_graph()
