"""LangGraph workflow for Genie AI food-ordering agent.

Uses Gemini (configured via GEMINI_API_KEY / GEMINI_MODEL) when available.
All commerce operations flow exclusively through the live MCP client wrapper.
Order placement is gated by the deterministic state machine in `safety.py`.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.agent.runner import execute_confirm_order_node, execute_llm_turn_node
from app.agent.safety import can_execute_place_order
from app.config import settings


class GenieState(TypedDict, total=False):
    conversation_id: str
    user_id: str
    user_message: str
    bearer_token: str
    agent_state: str
    context: dict[str, Any]
    pending_confirmation_id: str | None
    pending_high_value_challenge_id: str | None
    history_messages: list[dict[str, str]]
    user_memory_summary: str | None
    soft_context: dict[str, Any] | None
    event_callback: Any
    previewed_this_turn: bool
    proposed_action: str | None
    tool_trace: list[dict[str, Any]]
    recommendations: list[dict[str, Any]]
    cart_summary: dict[str, Any] | None
    confirmation_summary: dict[str, Any] | None
    order_result: dict[str, Any] | None
    token_usage: dict[str, Any]
    response: str
    error: str | None


def _classify_turn(state: GenieState) -> GenieState:
    msg = state.get("user_message", "").strip()
    agent_state = state.get("agent_state", "BROWSING")

    if can_execute_place_order(msg, agent_state, state.get("previewed_this_turn", False)):
        return {**state, "proposed_action": "CONFIRM_ORDER"}

    if not settings.gemini_api_key:
        return {
            **state,
            "proposed_action": "MISSING_GEMINI_KEY",
            "response": (
                "GEMINI_API_KEY is not configured in the local .env file yet. "
                "Add your Gemini API key to .env to enable live natural-language "
                "responses and Gemini-driven MCP tool calling."
            ),
            "token_usage": {
                "model": settings.gemini_model,
                "model_calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
            },
            "error": "GEMINI_API_KEY_MISSING",
        }

    return {**state, "proposed_action": "LLM_TURN"}


def _route_after_classify(state: GenieState) -> str:
    action = state.get("proposed_action")
    if action == "MISSING_GEMINI_KEY":
        return "done"
    if action == "CONFIRM_ORDER":
        return "execute_confirm_order"
    return "execute_llm_turn"


def build_genie_graph():
    graph = StateGraph(GenieState)
    graph.add_node("classify", _classify_turn)
    graph.add_node("execute_confirm_order", execute_confirm_order_node)
    graph.add_node("execute_llm_turn", execute_llm_turn_node)

    graph.set_entry_point("classify")
    graph.add_conditional_edges(
        "classify",
        _route_after_classify,
        {
            "done": END,
            "execute_confirm_order": "execute_confirm_order",
            "execute_llm_turn": "execute_llm_turn",
        },
    )
    graph.add_edge("execute_confirm_order", END)
    graph.add_edge("execute_llm_turn", END)
    return graph.compile()


genie_graph = build_genie_graph()
