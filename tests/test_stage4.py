import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dish, Restaurant, User  # noqa: E402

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


def _find_dish(city: str, veg_type: str = "veg", is_open: bool = True, has_allergen: str | None = None, exclude_allergen: str | None = None):
    db = SessionLocal()
    try:
        q = db.query(Dish).join(Restaurant).filter(Restaurant.city == city, Restaurant.is_open.is_(is_open), Dish.veg_type == veg_type)
        for d in q.all():
            al = set(d.allergens or [])
            if has_allergen and has_allergen not in al:
                continue
            if exclude_allergen and exclude_allergen in al:
                continue
            return d.id, d.restaurant_id, d.price_paise
        raise AssertionError("No matching dish found in seeded dataset")
    finally:
        db.close()


def test_cart_lifecycle_merge_versioning_and_clear():
    headers, uid = _eval_headers(diet="veg", city="Hyderabad", budget=2000)
    dish_id, rest_id, price_paise = _find_dish("Hyderabad", veg_type="veg")
    try:
        c0 = client.get("/api/cart", headers=headers).json()
        assert c0["items"] == []
        assert c0["version"] == 1
        assert c0["total_paise"] == 0

        # Add dish
        c1 = client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, "quantity": 1})
        assert c1.status_code == 200
        b1 = c1.json()
        assert b1["version"] == 2
        assert b1["total_quantity"] == 1
        assert b1["total_paise"] == price_paise
        assert b1["restaurant_id"] == rest_id
        item_id = b1["items"][0]["id"]

        # Add same dish again -> merges quantity
        c2 = client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, "quantity": 2})
        assert c2.status_code == 200
        b2 = c2.json()
        assert b2["version"] == 3
        assert len(b2["items"]) == 1
        assert b2["total_quantity"] == 3
        assert b2["total_paise"] == price_paise * 3

        # Update quantity
        c3 = client.patch(f"/api/cart/items/{item_id}", headers=headers, json={"quantity": 2})
        assert c3.status_code == 200
        assert c3.json()["version"] == 4
        assert c3.json()["total_quantity"] == 2

        # Clear cart
        c4 = client.delete("/api/cart", headers=headers)
        assert c4.status_code == 200
        assert c4.json()["version"] == 5
        assert c4.json()["items"] == []
    finally:
        _cleanup(uid)


def test_cart_diet_allergen_closed_and_city_guardrails():
    veg_h, veg_uid = _eval_headers(diet="veg", allergens=["groundnuts"], city="Hyderabad")
    nonveg_dish, _, _ = _find_dish("Hyderabad", veg_type="nonveg")
    peanut_dish, _, _ = _find_dish("Hyderabad", veg_type="veg", has_allergen="peanut")
    closed_dish, _, _ = _find_dish("Hyderabad", veg_type="veg", is_open=False) if False else (None, None, None)
    mumbai_dish, _, _ = _find_dish("Mumbai", veg_type="veg")

    db = SessionLocal()
    try:
        closed_rest = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).first()
        assert closed_rest is not None
        cd = db.query(Dish).filter(Dish.restaurant_id == closed_rest.id, Dish.veg_type == "veg").first()
        closed_dish = cd.id if cd else None
        closed_city = closed_rest.city
    finally:
        db.close()

    try:
        # Diet violation
        r_nv = client.post("/api/cart/items", headers=veg_h, json={"dish_id": nonveg_dish, "quantity": 1})
        assert r_nv.status_code == 400
        assert r_nv.json()["detail"]["error"]["code"] == "DIET_VIOLATION"

        # Allergen violation (groundnuts -> peanut)
        r_al = client.post("/api/cart/items", headers=veg_h, json={"dish_id": peanut_dish, "quantity": 1})
        assert r_al.status_code == 400
        assert r_al.json()["detail"]["error"]["code"] == "ALLERGEN_VIOLATION"

        # City mismatch
        r_city = client.post("/api/cart/items", headers=veg_h, json={"dish_id": mumbai_dish, "quantity": 1})
        assert r_city.status_code == 400
        assert r_city.json()["detail"]["error"]["code"] == "CITY_MISMATCH"

        # Rejected mutations must NOT increment version
        assert client.get("/api/cart", headers=veg_h).json()["version"] == 1

        # Closed restaurant
        if closed_dish:
            ch, cuid = _eval_headers(diet="nonveg", city=closed_city)
            try:
                r_cl = client.post("/api/cart/items", headers=ch, json={"dish_id": closed_dish, "quantity": 1})
                assert r_cl.status_code == 400
                assert r_cl.json()["detail"]["error"]["code"] == "RESTAURANT_CLOSED"
            finally:
                _cleanup(cuid)
    finally:
        _cleanup(veg_uid)


def test_cart_budget_enforcement_and_restaurant_conflict():
    dish_id, rest_id, price_paise = _find_dish("Bengaluru", veg_type="veg")
    # Budget just above 1x price, below 2x price
    budget_inr = (price_paise / 100) + 1.0
    headers, uid = _eval_headers(diet="veg", city="Bengaluru", budget=budget_inr)
    try:
        ok = client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, "quantity": 1})
        assert ok.status_code == 200
        v_before = ok.json()["version"]

        exceed = client.post("/api/cart/items", headers=headers, json={"dish_id": dish_id, "quantity": 1})
        assert exceed.status_code == 400
        assert exceed.json()["detail"]["error"]["code"] == "BUDGET_EXCEEDED"
        assert client.get("/api/cart", headers=headers).json()["version"] == v_before

        # Different restaurant conflict
        db = SessionLocal()
        try:
            other_dish = (
                db.query(Dish)
                .join(Restaurant)
                .filter(
                    Restaurant.city == "Bengaluru",
                    Restaurant.is_open.is_(True),
                    Restaurant.id != rest_id,
                    Dish.veg_type == "veg",
                )
                .first()
            )
            other_id = other_dish.id
        finally:
            db.close()

        conflict = client.post("/api/cart/items", headers=headers, json={"dish_id": other_id, "quantity": 1})
        assert conflict.status_code == 409
        assert conflict.json()["detail"]["error"]["code"] == "RESTAURANT_CONFLICT"
    finally:
        _cleanup(uid)


def test_cart_cross_user_isolation():
    h1, u1 = _eval_headers(diet="veg", city="Hyderabad")
    h2, u2 = _eval_headers(diet="veg", city="Hyderabad")
    dish_id, _, _ = _find_dish("Hyderabad", veg_type="veg")
    try:
        item_id = client.post("/api/cart/items", headers=h1, json={"dish_id": dish_id, "quantity": 1}).json()["items"][0]["id"]
        assert client.get("/api/cart", headers=h2).json()["items"] == []
        assert client.patch(f"/api/cart/items/{item_id}", headers=h2, json={"quantity": 2}).status_code == 403
        assert client.delete(f"/api/cart/items/{item_id}", headers=h2).status_code == 403
    finally:
        _cleanup(u1)
        _cleanup(u2)
