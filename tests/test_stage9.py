import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User, UserPreferenceMemory  # noqa: E402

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


def test_preferences_memory_crud_toggle_and_isolation():
    h1, u1 = _eval_headers()
    h2, u2 = _eval_headers()
    try:
        # Insert a preference row for user 1
        db = SessionLocal()
        try:
            pref = UserPreferenceMemory(
                user_id=u1,
                pref_type="cuisine",
                pref_value="South Indian",
                source="inferred",
                frequency=3,
            )
            db.add(pref)
            db.commit()
            db.refresh(pref)
            pref_id = pref.id
        finally:
            db.close()

        # Owner sees it
        r1 = client.get("/api/preferences", headers=h1)
        assert r1.status_code == 200
        assert r1.json()["memory_enabled"] is True
        assert len(r1.json()["preferences"]) == 1

        # Other user cannot see or delete it
        r2 = client.get("/api/preferences", headers=h2)
        assert r2.json()["preferences"] == []
        assert client.delete(f"/api/preferences/{pref_id}", headers=h2).status_code == 403

        # Toggle memory off
        tog = client.patch("/api/preferences/settings", headers=h1, json={"memory_enabled": False})
        assert tog.status_code == 200
        assert tog.json()["memory_enabled"] is False

        # Delete & verify empty
        assert client.delete(f"/api/preferences/{pref_id}", headers=h1).status_code == 204
        assert client.get("/api/preferences", headers=h1).json()["preferences"] == []
    finally:
        _cleanup(u1)
        _cleanup(u2)


def test_stream_endpoints_require_auth():
    assert client.post("/api/chat/conversations/fake-id/stream", json={"message": "hi"}).status_code == 401
    assert client.get("/api/orders/fake-id/stream").status_code == 401
