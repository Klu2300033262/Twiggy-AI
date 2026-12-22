from __future__ import annotations

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from app.agent.graph import genie_graph
from app.agent.runner import run_genie_turn
from app.routers.chat import _build_agent_context_inputs
from app.routers.groups import GroupPlaceRequest
from app.routers.orders import PlaceOrderRequest
from app.services import context as context_svc


def test_soft_context_meal_periods_ist():
    morning = datetime(2026, 12, 22, 8, 30, tzinfo=context_svc.IST)
    lunch = datetime(2026, 12, 22, 13, 0, tzinfo=context_svc.IST)
    snacks = datetime(2026, 12, 22, 17, 15, tzinfo=context_svc.IST)
    dinner = datetime(2026, 12, 22, 20, 45, tzinfo=context_svc.IST)
    late = datetime(2026, 12, 22, 23, 30, tzinfo=context_svc.IST)

    assert context_svc.get_meal_period(morning) == "breakfast"
    assert context_svc.get_meal_period(lunch) == "lunch"
    assert context_svc.get_meal_period(snacks) == "evening_snacks"
    assert context_svc.get_meal_period(dinner) == "dinner"
    assert context_svc.get_meal_period(late) == "late_night"


def test_open_meteo_weather_caching_and_fallback():
    context_svc._WEATHER_CACHE.clear()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "current": {"temperature_2m": 24.5, "precipitation": 0.0, "weather_code": 1}
    }

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.get.return_value = mock_resp

    with patch("app.services.context.httpx.AsyncClient", return_value=mock_client):
        w1 = asyncio.run(context_svc.fetch_city_weather("Hyderabad"))
        w2 = asyncio.run(context_svc.fetch_city_weather("Hyderabad"))

    assert w1 is not None
    assert w1["source"] == "open-meteo"
    assert w1["temperature_c"] == 24.5
    assert w1["condition"] == "partly_cloudy"
    assert w2 == w1
    assert mock_client.get.call_count == 1  # cached

    # Unsupported city returns None cleanly
    assert asyncio.run(context_svc.fetch_city_weather("Atlantis")) is None


def test_open_meteo_weather_offline_fallback():
    context_svc._WEATHER_CACHE.clear()
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.get.side_effect = RuntimeError("network offline")

    with patch("app.services.context.httpx.AsyncClient", return_value=mock_client):
        w = asyncio.run(context_svc.fetch_city_weather("Mumbai"))
    assert w is None


def test_phone_validation_on_order_and_group_schemas():
    # Valid 10 digits or omitted
    assert PlaceOrderRequest(contact_phone="9876543210").contact_phone == "9876543210"
    assert PlaceOrderRequest(contact_phone="").contact_phone is None
    assert PlaceOrderRequest().contact_phone is None
    assert GroupPlaceRequest(contact_phone="9123456789").contact_phone == "9123456789"
    assert GroupPlaceRequest().contact_phone is None

    # Invalid phone numbers rejected
    for bad in ("12345", "12345678901", "98765abcde", "+919876543210"):
        with pytest.raises(ValidationError):
            PlaceOrderRequest(contact_phone=bad)
        with pytest.raises(ValidationError):
            GroupPlaceRequest(contact_phone=bad)


def test_langgraph_invoked_and_token_usage_aggregated(monkeypatch):
    fake_ai_msg = AIMessage(
        content="Here are some vegetarian options under INR 300.",
        usage_metadata={"input_tokens": 120, "output_tokens": 35, "total_tokens": 155},
    )

    class _FakeLLM:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            return fake_ai_msg

        async def astream(self, messages):
            yield fake_ai_msg

    monkeypatch.setattr("app.agent.runner.settings.gemini_api_key", "dummy-test-key")
    monkeypatch.setattr("app.agent.runner.ChatGoogleGenerativeAI", lambda **kwargs: _FakeLLM())

    events: list[tuple[str, dict]] = []

    async def _cb(ev: str, data: dict):
        events.append((ev, data))

    res = asyncio.run(
        run_genie_turn(
            user_message="Find veg food under 300",
            bearer_token="tok",
            agent_state="BROWSING",
            context={},
            pending_confirmation_id=None,
            pending_high_value_challenge_id=None,
            history_messages=[],
            user_memory_summary="Saved preferences: cuisine=South Indian (x2)",
            soft_context={"meal_period": "lunch"},
            event_callback=_cb,
        )
    )

    assert "Here are some vegetarian options" in res["response"]
    assert res["token_usage"]["input_tokens"] == 120
    assert res["token_usage"]["output_tokens"] == 35
    assert res["token_usage"]["total_tokens"] == 155
    assert res["token_usage"]["model_calls"] == 1
    assert any(ev == "text_delta" for ev, _ in events)
    assert genie_graph is not None


def test_memory_context_respects_enable_flag():
    from app.database import SessionLocal
    from app.models import User, UserPreferenceMemory, UserProfile
    from app.security import hash_password

    db = SessionLocal()
    try:
        u = User(name="Mem Tester", email="mem_tester_12@example.com", password_hash=hash_password("Pass123!"))
        db.add(u)
        db.flush()
        prof = UserProfile(user_id=u.id, city="Hyderabad", diet="veg", allergens=[], allergens_raw=[], memory_enabled=True)
        db.add(prof)
        db.add(
            UserPreferenceMemory(user_id=u.id, pref_type="cuisine", pref_value="South Indian", source="order", frequency=3)
        )
        db.commit()

        with patch("app.routers.chat.fetch_city_weather", AsyncMock(return_value=None)):
            mem_on, soft_on = asyncio.run(_build_agent_context_inputs(db, u.id))
        assert mem_on is not None
        assert "South Indian" in mem_on
        assert soft_on["city"] == "Hyderabad"

        prof.memory_enabled = False
        db.commit()

        with patch("app.routers.chat.fetch_city_weather", AsyncMock(return_value=None)):
            mem_off, _ = asyncio.run(_build_agent_context_inputs(db, u.id))
        assert mem_off is None
    finally:
        db.query(UserPreferenceMemory).filter(UserPreferenceMemory.user_id == u.id).delete()
        db.query(UserProfile).filter(UserProfile.user_id == u.id).delete()
        db.query(User).filter(User.id == u.id).delete()
        db.commit()
        db.close()


def test_mcp_accepts_production_host_header_without_redirect():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        tok = client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Hyderabad", "budget": 500},
        ).json()["token"]
        resp = client.post(
            "/mcp",
            headers={
                "Host": "twiggy-ai.onrender.com",
                "Authorization": f"Bearer {tok}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "prod-host-test", "version": "1.0"},
                },
            },
            follow_redirects=False,
        )
        assert resp.status_code == 200


def test_default_mcp_server_url_uses_port_env(monkeypatch):
    from app.config import _default_mcp_server_url

    monkeypatch.setenv("PORT", "10000")
    assert _default_mcp_server_url() == "http://127.0.0.1:10000/mcp"


def test_mcp_client_port_fallback_on_connection_error(monkeypatch):
    from app.agent import mcp_client

    calls: list[str] = []

    async def _fake_invoke(target_url: str, tool_name: str, arguments: dict, headers: dict):
        calls.append(target_url)
        if target_url == "http://127.0.0.1:8000/mcp":
            raise ConnectionError("port 8000 closed")
        return {"ok": True, "data": {"items": [], "total_quantity": 0, "total_inr": 0}}

    monkeypatch.setenv("PORT", "10000")
    monkeypatch.setattr(mcp_client.settings, "mcp_server_url", "http://127.0.0.1:8000/mcp")
    monkeypatch.setattr(mcp_client, "_invoke_once", _fake_invoke)

    payload, trace = asyncio.run(mcp_client.call_mcp_tool("view_cart", {}, "tok"))
    assert payload["ok"] is True
    assert trace["status"] == "success"
    assert calls == ["http://127.0.0.1:8000/mcp", "http://127.0.0.1:10000/mcp"]
