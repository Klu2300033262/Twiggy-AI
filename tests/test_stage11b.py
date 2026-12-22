import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dish, Restaurant, User  # noqa: E402

client = TestClient(app)


def _eval_headers(diet: str = "veg", allergens=None, city: str = "Hyderabad"):
    r = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": 2000},
    )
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


def test_group_ordering_invites_guardrails_and_isolation():
    h_host, u_host = _eval_headers(diet="veg", allergens=["peanut"], city="Hyderabad")
    h_mem, u_mem = _eval_headers(diet="nonveg", allergens=[], city="Hyderabad")
    h_out, u_out = _eval_headers(diet="veg", allergens=[], city="Hyderabad")

    db = SessionLocal()
    try:
        rest = db.query(Restaurant).filter(Restaurant.city == "Hyderabad", Restaurant.is_open.is_(True)).first()
        veg_dish = db.query(Dish).filter(Dish.restaurant_id == rest.id, Dish.veg_type == "veg").all()
        safe_veg = next(d for d in veg_dish if "peanut" not in (d.allergens or []))
        nonveg_dish = db.query(Dish).filter(Dish.restaurant_id == rest.id, Dish.veg_type == "nonveg").first()
        rest_id, safe_veg_id = rest.id, safe_veg.id
        nonveg_id = nonveg_dish.id if nonveg_dish else None
    finally:
        db.close()

    try:
        # Host creates group
        g = client.post(
            "/api/groups",
            headers=h_host,
            json={"name": "Team Lunch", "restaurant_id": rest_id, "budget": 1500},
        )
        assert g.status_code == 201
        gb = g.json()
        group_id = gb["group_id"]
        invite_token = gb["invite_token"]

        # Unrelated user cannot access group
        assert client.get(f"/api/groups/{group_id}", headers=h_out).status_code == 403

        # Member joins via invite link (idempotent)
        j1 = client.post("/api/groups/join", headers=h_mem, json={"invite_token": invite_token})
        assert j1.status_code == 200
        assert len(j1.json()["members"]) == 2
        j2 = client.post("/api/groups/join", headers=h_mem, json={"invite_token": invite_token})
        assert j2.status_code == 200
        assert len(j2.json()["members"]) == 2

        # Host adds eligible veg dish
        a1 = client.post(
            f"/api/groups/{group_id}/cart/items",
            headers=h_host,
            json={"dish_id": safe_veg_id, "quantity": 1},
        )
        assert a1.status_code == 200
        host_item_id = a1.json()["items"][0]["id"]

        # Member cannot delete host's item
        assert client.delete(f"/api/groups/{group_id}/cart/items/{host_item_id}", headers=h_mem).status_code == 403

        # Host diet guardrail still enforced
        if nonveg_id:
            bad = client.post(
                f"/api/groups/{group_id}/cart/items",
                headers=h_host,
                json={"dish_id": nonveg_id, "quantity": 1},
            )
            assert bad.status_code == 400
            assert bad.json()["detail"]["error"]["code"] == "DIET_VIOLATION"

        # Member cannot cancel group
        assert client.post(f"/api/groups/{group_id}/cancel", headers=h_mem).status_code == 403

        # Host cancels group
        c = client.post(f"/api/groups/{group_id}/cancel", headers=h_host)
        assert c.status_code == 200
        assert c.json()["status"] == "CANCELLED"
    finally:
        _cleanup(u_host)
        _cleanup(u_mem)
        _cleanup(u_out)


def test_group_preview_place_host_only_and_personal_cart_isolated():
    h_host, u_host = _eval_headers(diet="veg", allergens=["peanut"], city="Hyderabad")
    h_mem, u_mem = _eval_headers(diet="nonveg", allergens=[], city="Hyderabad")

    db = SessionLocal()
    try:
        rest = db.query(Restaurant).filter(Restaurant.city == "Hyderabad", Restaurant.is_open.is_(True)).first()
        veg_dish = next(
            d
            for d in db.query(Dish).filter(Dish.restaurant_id == rest.id, Dish.veg_type == "veg").all()
            if "peanut" not in (d.allergens or [])
        )
        rest_id, safe_veg_id = rest.id, veg_dish.id
    finally:
        db.close()

    try:
        g = client.post(
            "/api/groups",
            headers=h_host,
            json={"name": "Checkout Group", "restaurant_id": rest_id, "budget": 1500},
        ).json()
        gid = g["group_id"]
        invite = g["invite_token"]
        client.post("/api/groups/join", headers=h_mem, json={"invite_token": invite})

        added = client.post(
            f"/api/groups/{gid}/cart/items",
            headers=h_host,
            json={"dish_id": safe_veg_id, "quantity": 1},
        )
        assert added.status_code == 200
        item_id = added.json()["items"][0]["id"]

        # Update own item quantity
        patched = client.patch(
            f"/api/groups/{gid}/cart/items/{item_id}",
            headers=h_host,
            json={"quantity": 2},
        )
        assert patched.status_code == 200

        # Member cannot preview or place
        assert client.post(f"/api/groups/{gid}/preview", headers=h_mem).status_code == 403
        assert client.post(f"/api/groups/{gid}/place", headers=h_mem, json={"confirmation_id": "x"}).status_code == 403

        # Host previews (no order created)
        prev = client.post(f"/api/groups/{gid}/preview", headers=h_host)
        assert prev.status_code == 200
        conf_id = prev.json()["confirmation_id"]
        assert client.get(f"/api/groups/{gid}", headers=h_host).json()["status"] == "OPEN"

        # Host places order
        placed = client.post(f"/api/groups/{gid}/place", headers=h_host, json={"confirmation_id": conf_id})
        assert placed.status_code == 200
        assert placed.json()["status"] == "PLACED"

        # Reused confirmation / double order rejected
        assert client.post(f"/api/groups/{gid}/place", headers=h_host, json={"confirmation_id": conf_id}).status_code == 409

        # Personal cart untouched (empty)
        assert client.get("/api/cart", headers=h_host).json()["items"] == []

        # Group SSE requires auth
        assert client.get(f"/api/groups/{gid}/stream").status_code == 401
    finally:
        _cleanup(u_host)
        _cleanup(u_mem)
