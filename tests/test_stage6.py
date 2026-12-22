import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.mcp_server import (  # noqa: E402
    _current_user_id,
    add_to_cart,
    cancel_order,
    get_menu,
    mcp,
    place_order,
    preview_order,
    search_restaurants,
    track_order,
    view_cart,
)
from app.models import Dish, Restaurant, User  # noqa: E402

client = TestClient(app)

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


def _eval_user(diet: str = "veg", allergens=None, city: str = "Hyderabad", budget=1000):
    r = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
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


def test_mcp_auth_required_on_http_endpoint():
    assert client.post("/mcp", json={}).status_code == 401
    assert client.post("/mcp", headers={"Authorization": "Bearer invalid"}, json={}).status_code == 401


def test_mcp_registers_all_eight_mandatory_tools():
    tool_names = {t.name for t in mcp._tool_manager.list_tools()}
    assert EXPECTED_TOOLS.issubset(tool_names)


def test_mcp_end_to_end_commerce_guardrails_and_isolation():
    _, u1 = _eval_user(diet="veg", allergens=["peanuts"], city="Hyderabad", budget=1000)
    _, u2 = _eval_user(diet="veg", allergens=[], city="Hyderabad", budget=1000)

    db = SessionLocal()
    try:
        nonveg_dish = (
            db.query(Dish)
            .join(Restaurant)
            .filter(Restaurant.city == "Hyderabad", Restaurant.is_open.is_(True), Dish.veg_type == "nonveg")
            .first()
        )
        nonveg_id = nonveg_dish.id
    finally:
        db.close()

    try:
        t1 = _current_user_id.set(u1)
        try:
            sr = search_restaurants(max_price=300, page_size=5)
            assert sr["ok"] is True
            rest = sr["data"]["restaurants"][0]
            dish = rest["dishes"][0]

            mr = get_menu(restaurant_id=rest["id"])
            assert mr["ok"] is True

            # Direct guardrail attack: veg user adding nonveg dish
            bad = add_to_cart(dish_id=nonveg_id, quantity=1)
            assert bad["ok"] is False
            assert bad["error"]["code"] == "DIET_VIOLATION"

            # Valid add -> view -> preview -> place -> track -> cancel
            ar = add_to_cart(dish_id=dish["id"], quantity=1)
            assert ar["ok"] is True

            vr = view_cart()
            assert vr["ok"] is True
            assert vr["data"]["total_quantity"] == 1

            pr = preview_order()
            assert pr["ok"] is True
            conf_id = pr["data"]["confirmation_id"]

            plr = place_order(confirmation_id=conf_id)
            assert plr["ok"] is True
            order_id = plr["data"]["order_id"]
            assert plr["data"]["status"] == "PLACED"

            tr = track_order(order_id=order_id)
            assert tr["ok"] is True
            assert tr["data"]["order_id"] == order_id
        finally:
            _current_user_id.reset(t1)

        # Cross-user isolation via MCP
        t2 = _current_user_id.set(u2)
        try:
            assert track_order(order_id=order_id)["error"]["code"] == "FORBIDDEN"
            assert cancel_order(order_id=order_id)["error"]["code"] == "FORBIDDEN"
        finally:
            _current_user_id.reset(t2)

        # Owner cancels
        t1 = _current_user_id.set(u1)
        try:
            cr = cancel_order(order_id=order_id, reason="Stage 6 test")
            assert cr["ok"] is True
            assert cr["data"]["status"] == "CANCELLED"
        finally:
            _current_user_id.reset(t1)
    finally:
        _cleanup(u1)
        _cleanup(u2)
