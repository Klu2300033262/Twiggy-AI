import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agent.safety import (  # noqa: E402
    STATE_AWAITING_CONFIRMATION,
    STATE_AWAITING_HIGH_VALUE_CONFIRMATION,
    STATE_BROWSING,
    can_execute_place_order,
    is_explicit_order_confirmation,
)
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402

client = TestClient(app)


def _eval_headers(city: str = "Hyderabad"):
    r = client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": city})
    assert r.status_code == 200
    token = r.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    uid = client.get("/api/auth/me", headers=headers).json()["id"]
    return headers, uid


def _cleanup(uid: str) -> None:
    db = SessionLocal()
    try:
        u = db.get(User, uid)
        if u is not None:
            db.delete(u)
            db.commit()
    finally:
        db.close()


def test_deterministic_consent_gate():
    # Cannot confirm while browsing
    assert is_explicit_order_confirmation("yes", STATE_BROWSING) is False
    # Same-turn preview+place blocked
    assert can_execute_place_order("yes, place the order", STATE_AWAITING_CONFIRMATION, previewed_this_turn=True) is False
    # Valid explicit confirmation
    assert can_execute_place_order("Yes, place the order.", STATE_AWAITING_CONFIRMATION, previewed_this_turn=False) is True
    assert can_execute_place_order("confirm", STATE_AWAITING_HIGH_VALUE_CONFIRMATION, previewed_this_turn=False) is True
    # Negations and conditionals rejected
    assert is_explicit_order_confirmation("No, wait", STATE_AWAITING_CONFIRMATION) is False
    assert is_explicit_order_confirmation("Yes, but remove the starter", STATE_AWAITING_CONFIRMATION) is False
    assert is_explicit_order_confirmation("Only order if it arrives in 20 minutes", STATE_AWAITING_CONFIRMATION) is False
    assert is_explicit_order_confirmation("I was asking about the price", STATE_AWAITING_CONFIRMATION) is False


def test_chat_conversations_persistence_and_isolation():
    h1, u1 = _eval_headers()
    h2, u2 = _eval_headers()
    try:
        c = client.post("/api/chat/conversations", headers=h1)
        assert c.status_code == 201
        conv_id = c.json()["conversation_id"]
        assert c.json()["agent_state"] == "BROWSING"

        # Send message (handles missing GEMINI_API_KEY gracefully without fabricating response)
        msg = client.post(
            f"/api/chat/conversations/{conv_id}/messages",
            headers=h1,
            json={"message": "Find vegetarian food under 300"},
        )
        assert msg.status_code == 200
        assert msg.json()["conversation_id"] == conv_id

        # Persisted in conversation history
        detail = client.get(f"/api/chat/conversations/{conv_id}", headers=h1)
        assert detail.status_code == 200
        assert len(detail.json()["messages"]) == 2

        # Cross-user isolation
        assert client.get(f"/api/chat/conversations/{conv_id}", headers=h2).status_code == 403
        assert (
            client.post(
                f"/api/chat/conversations/{conv_id}/messages",
                headers=h2,
                json={"message": "Hello"},
            ).status_code
            == 403
        )
    finally:
        _cleanup(u1)
        _cleanup(u2)
