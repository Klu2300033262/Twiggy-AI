"""Thin MCP Streamable HTTP client wrapper for the Genie agent.

Uses the verified `mcp 2.4.0` client API (`create_mcp_http_client` +
`streamable_http_client`). The Genie agent uses this client exclusively for
commerce operations and never imports commerce service functions directly.
"""

from __future__ import annotations

import json
import time
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from app.config import settings


def _extract_json(result) -> dict[str, Any]:
    if getattr(result, "content", None) and hasattr(result.content[0], "text"):
        try:
            return json.loads(result.content[0].text)
        except json.JSONDecodeError:
            return {"ok": False, "error": {"code": "INVALID_TOOL_RESPONSE", "message": "Non-JSON tool response."}}
    return {"ok": False, "error": {"code": "EMPTY_TOOL_RESPONSE", "message": "Empty tool response."}}


async def call_mcp_tool(
    tool_name: str,
    arguments: dict[str, Any],
    bearer_token: str,
    mcp_url: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Invoke a single MCP tool over real Streamable HTTP.

    Returns `(payload, trace_entry)` with all secret tokens redacted.
    """
    target_url = mcp_url or settings.mcp_server_url
    headers = {"Authorization": f"Bearer {bearer_token}"}
    start = time.monotonic()

    sanitized_args = {
        k: ("<redacted>" if k in {"confirmation_id", "high_value_challenge_id"} else v)
        for k, v in arguments.items()
    }

    try:
        async with create_mcp_http_client(headers=headers) as mcp_http:
            async with streamable_http_client(target_url, http_client=mcp_http) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    raw_result = await session.call_tool(tool_name, arguments)
                    payload = _extract_json(raw_result)
    except Exception as exc:
        duration_ms = round((time.monotonic() - start) * 1000, 1)
        return (
            {"ok": False, "error": {"code": "MCP_CONNECTION_ERROR", "message": str(exc)}},
            {
                "tool": tool_name,
                "arguments": sanitized_args,
                "status": "error",
                "duration_ms": duration_ms,
                "error_code": "MCP_CONNECTION_ERROR",
                "summary": "Failed to reach MCP server.",
            },
        )

    duration_ms = round((time.monotonic() - start) * 1000, 1)
    ok = bool(payload.get("ok"))
    err_code = None if ok else (payload.get("error") or {}).get("code")
    trace = {
        "tool": tool_name,
        "arguments": sanitized_args,
        "status": "success" if ok else "error",
        "duration_ms": duration_ms,
        "error_code": err_code,
        "summary": _summarize(tool_name, payload),
    }
    return payload, trace


def _summarize(tool_name: str, payload: dict[str, Any]) -> str:
    if not payload.get("ok"):
        err = payload.get("error") or {}
        return err.get("message") or f"{tool_name} failed."
    data = payload.get("data") or {}
    if tool_name == "search_restaurants":
        meta = data.get("metadata") or {}
        return f"Found {meta.get('total_matching_dishes', 0)} eligible dishes across {meta.get('total_matching_restaurants', 0)} restaurants."
    if tool_name == "view_cart":
        return f"Cart has {data.get('total_quantity', 0)} item(s), total INR {data.get('total_inr', 0)}."
    if tool_name == "preview_order":
        return f"Prepared order preview totaling INR {data.get('total_inr', 0)}."
    if tool_name == "place_order":
        if data.get("status") == "HIGH_VALUE_CONFIRMATION_REQUIRED":
            return "High-value confirmation required (order above INR 2,000)."
        return f"Order placed (status={data.get('status')})."
    if tool_name in {"track_order", "cancel_order"}:
        return f"Order status: {data.get('status')}."
    return f"{tool_name} completed."
