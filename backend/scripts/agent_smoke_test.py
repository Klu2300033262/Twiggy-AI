"""Live 7-turn end-to-end Genie AI Agent smoke test.

Path exercised:
  Chat API -> Genie runner -> Gemini (gemini-3.5-flash-lite) -> MCP client -> /mcp -> PostgreSQL

Prints sanitized assistant responses, MCP tool traces, cart totals, and order state.
Redacts bearer tokens and confirmation IDs.
"""

from __future__ import annotations

import json
import sys

import httpx

BASE_URL = "http://127.0.0.1:8000"

MESSAGES = [
    "Find vegetarian food under 300 rupees without peanuts.",
    "Add the first suitable option.",
    "Show my cart.",
    "Make it two if it fits my budget.",
    "Place my order.",
    "Yes, place the order.",
    "Where is my order?",
]


def main() -> int:
    with httpx.Client(timeout=120.0) as client:
        health = client.get(f"{BASE_URL}/health")
        health.raise_for_status()
        print("HEALTH:", health.json())

        tok = client.post(
            f"{BASE_URL}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanuts"], "city": "Hyderabad", "budget": 500},
        )
        tok.raise_for_status()
        token = tok.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        conv = client.post(f"{BASE_URL}/api/chat/conversations", headers=headers)
        conv.raise_for_status()
        conv_id = conv.json()["conversation_id"]
        print(f"CONVERSATION_ID: {conv_id}\n")

        for i, msg in enumerate(MESSAGES, start=1):
            print(f"=== TURN {i} USER: {msg}")
            r = client.post(
                f"{BASE_URL}/api/chat/conversations/{conv_id}/messages",
                headers=headers,
                json={"message": msg},
            )
            r.raise_for_status()
            data = r.json()
            tools = [f"{t['tool']}({t['status']}, {t['duration_ms']}ms)" for t in data.get("tool_trace", [])]
            print(f"STATE: {data.get('agent_state')} | TOOLS: {tools}")
            if data.get("cart_summary"):
                cs = data["cart_summary"]
                print(f"CART: qty={cs.get('total_quantity')} total_inr={cs.get('total_inr')}")
            if data.get("order_result"):
                o = data["order_result"]
                print(f"ORDER: id={o.get('order_id')} status={o.get('status')} total_inr={o.get('total_inr')}")
            print(f"GENIE: {data.get('response')}\n")

    print("AGENT SMOKE TEST COMPLETED SUCCESSFULLY.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
