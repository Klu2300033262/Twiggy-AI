"""Real MCP Streamable HTTP smoke test using the official Python MCP client SDK (mcp 2.4.0).

Connects to http://127.0.0.1:8000/mcp using a fresh token from /api/eval/token
and exercises all 8 mandatory MCP tools end-to-end. Prints sanitized output only.
"""

from __future__ import annotations

import asyncio
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

BASE_URL = "http://127.0.0.1:8000"
MCP_URL = f"{BASE_URL}/mcp"

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _extract_payload(result) -> dict:
    if result.content and hasattr(result.content[0], "text"):
        return json.loads(result.content[0].text)
    return {}


async def main() -> int:
    async with httpx.AsyncClient(timeout=30.0) as http:
        tok_resp = await http.post(
            f"{BASE_URL}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanuts"], "city": "Hyderabad", "budget": 1000},
        )
        tok_resp.raise_for_status()
        token = tok_resp.json()["token"]

    headers = {"Authorization": f"Bearer {token}"}
    async with create_mcp_http_client(headers=headers) as mcp_http:
        async with streamable_http_client(MCP_URL, http_client=mcp_http) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                tool_names = {t.name for t in tools_resp.tools}
                print("Discovered tools:", sorted(tool_names))
                assert EXPECTED_TOOLS.issubset(tool_names), f"Missing tools: {EXPECTED_TOOLS - tool_names}"

                search_res = _extract_payload(
                    await session.call_tool("search_restaurants", {"max_price": 300, "page_size": 3})
                )
                assert search_res["ok"] is True
                first_rest = search_res["data"]["restaurants"][0]
                first_dish = first_rest["dishes"][0]
                print(
                    f"Found restaurant={first_rest['id']} ({first_rest['name']}) "
                    f"dish={first_dish['id']} ({first_dish['name']}) "
                    f"price_inr={first_dish['price_inr']} eta={first_dish['delivery_eta_minutes']}m"
                )

                menu_res = _extract_payload(
                    await session.call_tool("get_menu", {"restaurant_id": first_rest["id"]})
                )
                assert menu_res["ok"] is True

                add_res = _extract_payload(
                    await session.call_tool("add_to_cart", {"dish_id": first_dish["id"], "quantity": 1})
                )
                assert add_res["ok"] is True

                view_res = _extract_payload(await session.call_tool("view_cart", {}))
                assert view_res["ok"] is True
                assert view_res["data"]["total_quantity"] == 1
                print(f"Cart total_inr={view_res['data']['total_inr']} version={view_res['data']['version']}")

                prev_res = _extract_payload(await session.call_tool("preview_order", {}))
                assert prev_res["ok"] is True
                conf_id = prev_res["data"]["confirmation_id"]
                print("Preview succeeded (confirmation_id=<redacted>)")

                place_res = _extract_payload(
                    await session.call_tool("place_order", {"confirmation_id": conf_id})
                )
                assert place_res["ok"] is True
                order_id = place_res["data"]["order_id"]
                print(f"Placed order_id={order_id} status={place_res['data']['status']}")

                track_res = _extract_payload(await session.call_tool("track_order", {"order_id": order_id}))
                assert track_res["ok"] is True
                print(f"Tracked order status={track_res['data']['status']}")

                cancel_res = _extract_payload(
                    await session.call_tool("cancel_order", {"order_id": order_id, "reason": "Smoke test"})
                )
                assert cancel_res["ok"] is True
                print(f"Cancelled order status={cancel_res['data']['status']}")

    print("MCP SMOKE TEST PASSED (all 8 tools verified over live Streamable HTTP).")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
