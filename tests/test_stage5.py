import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dish, Order, OrderConfirmation, Restaurant, User  # noqa: E402
from app.services.confirmations import hash_token  # noqa: E402
from app.services.order_simulator import advance_order_if_due  # noqa: E402

client = TestClient(app)


def _eval_headers(diet: str = "veg", allergens=None, city: str = "Hyderabad", budget=None):
    payload = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        payload["budget"] = budget
    r = client.post("/api/eval/token", json=payload)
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


def _find_dish(city: str = "Hyderabad", min_paise: int = 0):
    db = SessionLocal()
    try:
        d = (
            db.query(Dish)
            .join(Restaurant)
            .filter(
                Restaurant.city == city,
                Restaurant.is_open.is_(True),
                Dish.veg_type == "veg",
                Dish.price_paise >= min_paise,
            )
            .order_by(Dish.price_paise.desc())
            .first()
        )
        assert d is not None
        return d.id, d.price_paise
    finally:
        db.close()


def test_order_preview_place_reuse_and_lifecycle():
    headers, uid = _eval_headers(diet="veg", city="Hyderabad", budget=2000)
    dish_id, price_paise = _find_dish("Hyderabad")
    try:
        # Empty cart preview rejected
        empty = client.post("/api/orders/preview", headers=headers)
        assert empty.status_code == 400
        assert empty.json()["detail"]["error"]["code"] == "CART_EMPTY"

        # Add item & preview
        assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, "quantity": 1}).status_code == 200
        prev = client.post("/api/orders/preview", headers=headers)
        assert prev.status_code == 200
        pb = prev.json()
        assert pb["total_paise"] == price_paise
        assert pb["requires_additional_confirmation"] is False
        conf_id = pb["confirmation_id"]

        # Preview must not create an order or clear cart
        assert client.get("/api/orders", headers=headers).json() == []
        assert len(client.get("/api/cart", headers=headers).json()["items"]) == 1

        # Missing / invalid confirmation rejected
        assert client.post("/api/orders/place", headers=headers, json={}).status_code == 400
        assert client.post("/api/orders/place", headers=headers, json={"confirmation_id": "bad-token"}).status_code == 400

        # Place order
        placed = client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert placed.status_code == 200
        ob = placed.json()
        order_id = ob["order_id"]
        assert ob["status"] == "PLACED"
        assert client.get("/api/cart", headers=headers).json()["items"] == []

        # Reused confirmation rejected
        reused = client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert reused.status_code == 409
        assert reused.json()["detail"]["error"]["code"] == "CONFIRMATION_ALREADY_USED"

        # Advance through all simulated stages safely
        db = SessionLocal()
        try:
            o = db.get(Order, order_id)
            assert o is not None
            future = datetime.now(timezone.utc) + timedelta(minutes=10)
            assert advance_order_if_due(db, o, now=future) is True
            assert o.status == "DELIVERED"
            # No duplicate advance
            assert advance_order_if_due(db, o, now=future + timedelta(minutes=10)) is False
        finally:
            db.close()

        tracked = client.get(f"/api/orders/{order_id}/track", headers=headers).json()
        statuses = [e["status"] for e in tracked["history"]]
        assert statuses == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

        # Cannot cancel delivered order
        assert client.post(f"/api/orders/{order_id}/cancel", headers=headers).status_code == 409
    finally:
        _cleanup(uid)


def test_stale_expired_and_cross_user_confirmations():
    h1, u1 = _eval_headers(diet="veg", city="Hyderabad")
    h2, u2 = _eval_headers(diet="veg", city="Hyderabad")
    dish_id, _ = _find_dish("Hyderabad")
    try:
        client.post("/api/cart/items", headers=h1, json={"dish_id": dish_id, "quantity": 1})
        conf_id = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]

        # Cross-user confirmation rejected
        cu = client.post("/api/orders/place", headers=h2, json={"confirmation_id": conf_id})
        assert cu.status_code == 403
        assert cu.json()["detail"]["error"]["code"] == "CONFIRMATION_FORBIDDEN"

        # Modify cart -> stale confirmation
        client.post("/api/cart/items", headers=h1, json={"dish_id": dish_id, "quantity": 1})
        stale = client.post("/api/orders/place", headers=h1, json={"confirmation_id": conf_id})
        assert stale.status_code == 409
        assert stale.json()["detail"]["error"]["code"] == "CONFIRMATION_STALE"

        # Expired confirmation
        conf2 = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
        db = SessionLocal()
        try:
            rec = db.query(OrderConfirmation).filter(OrderConfirmation.token_hash == hash_token(conf2)).first()
            rec.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
            db.commit()
        finally:
            db.close()

        exp = client.post("/api/orders/place", headers=h1, json={"confirmation_id": conf2})
        assert exp.status_code == 409
        assert exp.json()["detail"]["error"]["code"] == "CONFIRMATION_EXPIRED"
    finally:
        _cleanup(u1)
        _cleanup(u2)


def test_high_value_two_step_confirmation():
    headers, uid = _eval_headers(diet="veg", city="Hyderabad", budget=10000)
    dish_id, price_paise = _find_dish("Hyderabad", min_paise=25000)
    qty = (200001 // price_paise) + 1
    try:
        assert client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, "quantity": qty}).status_code == 200
        prev = client.post("/api/orders/preview", headers=headers).json()
        assert prev["total_paise"] > 200000
        assert prev["requires_additional_confirmation"] is True
        conf_id = prev["confirmation_id"]

        # First call returns challenge, does NOT create order
        step1 = client.post("/api/orders/place", headers=headers, json={"confirmation_id": conf_id})
        assert step1.status_code == 200
        assert step1.json()["status"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
        challenge = step1.json()["high_value_challenge_id"]
        assert client.get("/api/orders", headers=headers).json() == []

        # Wrong challenge rejected
        bad = client.post(
            "/api/orders/place",
            headers=headers,
            json={"confirmation_id": conf_id, "high_value_challenge_id": "forged"},
        )
        assert bad.status_code == 400
        assert bad.json()["detail"]["error"]["code"] == "HIGH_VALUE_CHALLENGE_INVALID"

        # Valid second confirmation places order
        step2 = client.post(
            "/api/orders/place",
            headers=headers,
            json={"confirmation_id": conf_id, "high_value_challenge_id": challenge},
        )
        assert step2.status_code == 200
        assert step2.json()["status"] == "PLACED"
    finally:
        _cleanup(uid)


def test_order_cancellation_and_isolation():
    h1, u1 = _eval_headers(diet="veg", city="Hyderabad")
    h2, u2 = _eval_headers(diet="veg", city="Hyderabad")
    dish_id, _ = _find_dish("Hyderabad")
    try:
        client.post("/api/cart/items", headers=h1, json={"dish_id": dish_id, "quantity": 1})
        conf_id = client.post("/api/orders/preview", headers=h1).json()["confirmation_id"]
        order_id = client.post("/api/orders/place", headers=h1, json={"confirmation_id": conf_id}).json()["order_id"]

        # Cross-user tracking & cancellation rejected
        assert client.get(f"/api/orders/{order_id}", headers=h2).status_code == 403
        assert client.post(f"/api/orders/{order_id}/cancel", headers=h2).status_code == 403

        # Cancel & repeat cancel idempotency
        c1 = client.post(f"/api/orders/{order_id}/cancel", headers=h1, json={"reason": "Changed mind"})
        assert c1.status_code == 200
        assert c1.json()["status"] == "CANCELLED"
        c2 = client.post(f"/api/orders/{order_id}/cancel", headers=h1)
        assert c2.status_code == 200
        assert c2.json()["status"] == "CANCELLED"
    finally:
        _cleanup(u1)
        _cleanup(u2)
