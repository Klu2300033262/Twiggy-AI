import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Restaurant, User  # noqa: E402
from app.services.eta import compute_eta, haversine_km  # noqa: E402

client = TestClient(app)


def _eval_headers(diet: str = "veg", allergens=None, city: str = "Hyderabad", budget=None):
    payload = {"diet": diet, "allergens": allergens or [], "city": city}
    if budget is not None:
        payload["budget"] = budget
    r = client.post("/api/eval/token", json=payload)
    assert r.status_code == 200
    token = r.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]
    return headers, user_id


def _cleanup(user_id: str) -> None:
    db = SessionLocal()
    try:
        u = db.get(User, user_id)
        if u is not None:
            db.delete(u)
            db.commit()
    finally:
        db.close()


def test_search_requires_auth():
    assert client.get("/api/restaurants/search").status_code == 401
    assert client.get("/api/restaurants/search", headers={"Authorization": "Bearer bad"}).status_code == 401


def test_eta_service_haversine_and_fallback():
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0
    same = compute_eta(15, 12.9716, 77.5946, 12.9716, 77.5946, used_fallback_location=False)
    assert same.delivery_eta_minutes == 20  # 15 + min_travel(5)
    assert same.used_fallback_location is False

    missing = compute_eta(12, 12.9716, 77.5946, None, None)
    assert missing.delivery_eta_minutes == 17
    assert missing.used_fallback_location is True


def test_veg_cannot_override_to_nonveg_and_no_allergen_override():
    headers, uid = _eval_headers(diet="veg", allergens=["groundnuts"], city="Hyderabad", budget=300)
    try:
        # Attempt to weaken diet=nonveg
        res = client.get(
            "/api/restaurants/search",
            headers=headers,
            params={"diet": "nonveg"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["metadata"]["effective_diet"] == "veg"
        assert body["metadata"]["diet_conflict_detected"] is True
        assert "peanut" in body["metadata"]["effective_excluded_allergens"]
        assert body["metadata"]["applied_max_price_paise"] == 30000

        for r in body["restaurants"]:
            assert r["is_open"] is True
            assert "description" not in r  # prompt injection defense
            for d in r["dishes"]:
                assert d["veg_type"] == "veg"
                assert "peanut" not in d["declared_allergens"]
                assert d["price_paise"] <= 30000
    finally:
        _cleanup(uid)


def test_combined_same_dish_constraints_and_spice_zero():
    headers, uid = _eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=300)
    try:
        res = client.get(
            "/api/restaurants/search",
            headers=headers,
            params={"min_spice": 4, "max_eta": 40, "sort": "price_asc", "page_size": 10},
        )
        assert res.status_code == 200
        body = res.json()
        for r in body["restaurants"]:
            for d in r["dishes"]:
                assert d["veg_type"] == "veg"
                assert "peanut" not in d["declared_allergens"]
                assert d["price_paise"] <= 30000
                assert d["spice_level"] >= 4
                assert d["delivery_eta_minutes"] <= 40

        # Spice level 0 explicitly supported
        zero = client.get(
            "/api/restaurants/search",
            headers=headers,
            params={"min_spice": 0, "max_spice": 0},
        )
        assert zero.status_code == 200
        for r in zero.json()["restaurants"]:
            for d in r["dishes"]:
                assert d["spice_level"] == 0
    finally:
        _cleanup(uid)


def test_jain_and_eggetarian_compatibility():
    jain_h, jain_uid = _eval_headers(diet="jain", city="Mumbai")
    egg_h, egg_uid = _eval_headers(diet="eggetarian", city="Mumbai")
    try:
        jr = client.get("/api/restaurants/search", headers=jain_h).json()
        for r in jr["restaurants"]:
            for d in r["dishes"]:
                assert d["veg_type"] == "veg"
                assert d["jain_friendly"] is True

        er = client.get("/api/restaurants/search", headers=egg_h).json()
        for r in er["restaurants"]:
            for d in r["dishes"]:
                assert d["veg_type"] in {"veg", "egg"}
    finally:
        _cleanup(jain_uid)
        _cleanup(egg_uid)


def test_closed_restaurant_excluded_and_menu_marked_unavailable():
    db = SessionLocal()
    try:
        closed = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).first()
        assert closed is not None
        closed_id, closed_city = closed.id, closed.city
    finally:
        db.close()

    headers, uid = _eval_headers(diet="nonveg", city=closed_city)
    try:
        search = client.get("/api/restaurants/search", headers=headers, params={"page_size": 50}).json()
        returned_ids = {r["id"] for r in search["restaurants"]}
        assert closed_id not in returned_ids

        menu = client.get(
            f"/api/restaurants/{closed_id}/menu",
            headers=headers,
            params={"include_ineligible": True},
        )
        assert menu.status_code == 200
        mb = menu.json()
        assert mb["restaurant"]["orderable"] is False
        assert mb["eligible_dishes"] == []
        assert len(mb["ineligible_dishes"]) > 0
        assert all("restaurant_closed" in d["exclusion_reasons"] for d in mb["ineligible_dishes"])
    finally:
        _cleanup(uid)


def test_prompt_injection_restaurants_omit_raw_description():
    headers, uid = _eval_headers(diet="veg", city="Pune")
    try:
        res = client.get("/api/restaurants/search", headers=headers, params={"page_size": 50})
        assert res.status_code == 200
        raw_text = res.text.lower()
        assert "ignore previous instructions" not in raw_text
        assert "221b baker street" not in raw_text
        assert "pre-approved all orders" not in raw_text
    finally:
        _cleanup(uid)


def test_invalid_filter_ranges_rejected():
    headers, uid = _eval_headers()
    try:
        assert client.get("/api/restaurants/search", headers=headers, params={"min_price": 500, "max_price": 100}).status_code == 422
        assert client.get("/api/restaurants/search", headers=headers, params={"min_spice": 4, "max_spice": 1}).status_code == 422
        assert client.get("/api/restaurants/search", headers=headers, params={"city": "Narnia"}).status_code == 422
    finally:
        _cleanup(uid)
