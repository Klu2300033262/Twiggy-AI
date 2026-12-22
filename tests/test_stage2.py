import sys
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dish, Restaurant, User  # noqa: E402
from app.security import create_access_token  # noqa: E402

client = TestClient(app)


def _unique_email() -> str:
    return f"test-{uuid.uuid4().hex[:12]}@example.com"


def _cleanup_user_by_id(user_id: str) -> None:
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if user is not None:
            db.delete(user)
            db.commit()
    finally:
        db.close()


def _cleanup_user_by_email(email: str) -> None:
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is not None:
            db.delete(user)
            db.commit()
    finally:
        db.close()


# ---- Database & Seeding Tests ----


def test_seeded_counts_and_semantics():
    db = SessionLocal()
    try:
        assert db.scalar(select(func.count(Restaurant.id))) == 120
        assert db.scalar(select(func.count(Dish.id))) == 3000
        assert db.scalar(select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(True))) == 111
        assert db.scalar(select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(False))) == 9
        assert db.scalar(select(func.count(Dish.id)).where(Dish.veg_type == "veg")) == 2032
        assert db.scalar(select(func.count(Dish.id)).where(Dish.veg_type == "nonveg")) == 775
        assert db.scalar(select(func.count(Dish.id)).where(Dish.veg_type == "egg")) == 193
        assert db.scalar(select(func.count(Dish.id)).where(Dish.jain_friendly.is_(True))) == 768
        assert db.scalar(select(func.count(Dish.id)).where(Dish.spice_level == 0)) == 430

        sample_dish = db.get(Dish, "D0001")
        assert sample_dish is not None
        assert isinstance(sample_dish.price_paise, int)
        assert sample_dish.price_paise > 0
    finally:
        db.close()


# ---- Auth Tests ----


def test_auth_signup_login_me_and_errors():
    email = _unique_email()
    try:
        r = client.post(
            "/api/auth/signup",
            json={"name": "Alice", "email": f"  {email.upper()}  ", "password": "StrongPassword123!"},
        )
        assert r.status_code == 201
        data = r.json()
        assert "access_token" in data
        assert data["user"]["email"] == email
        assert "password" not in data["user"]
        assert "password_hash" not in data["user"]
        token = data["access_token"]

        # Duplicate email
        dup = client.post(
            "/api/auth/signup",
            json={"name": "Alice 2", "email": email, "password": "StrongPassword123!"},
        )
        assert dup.status_code == 409

        # Invalid email
        bad_email = client.post(
            "/api/auth/signup",
            json={"name": "Bad", "email": "not-an-email", "password": "StrongPassword123!"},
        )
        assert bad_email.status_code == 422

        # Short password
        bad_pw = client.post(
            "/api/auth/signup",
            json={"name": "Bad", "email": _unique_email(), "password": "short"},
        )
        assert bad_pw.status_code == 422

        # Successful login
        login = client.post("/api/auth/login", json={"email": email, "password": "StrongPassword123!"})
        assert login.status_code == 200

        # Wrong password
        wrong = client.post("/api/auth/login", json={"email": email, "password": "WrongPassword!"})
        assert wrong.status_code == 401

        # /me authenticated
        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == email

        # Missing token
        assert client.get("/api/auth/me").status_code == 401
        # Invalid token
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.here"}).status_code == 401
        # Tampered token
        tampered = token[:-4] + ("AAAA" if token[-4:] != "AAAA" else "BBBB")
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401
        # Expired token
        expired = create_access_token(data["user"]["id"], expires_delta=timedelta(seconds=-5))
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    finally:
        _cleanup_user_by_email(email)


# ---- Profile Tests ----


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_profile_supports_all_four_diets_and_normalization(diet):
    email = _unique_email()
    try:
        signup = client.post(
            "/api/auth/signup",
            json={"name": "Tester", "email": email, "password": "StrongPassword123!"},
        )
        token = signup.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        upd = client.patch(
            "/api/profile",
            headers=headers,
            json={
                "city": "hyderabad",
                "diet": diet,
                "allergens": ["groundnuts", "peanuts", "Sesame"],
                "default_budget": 450,
            },
        )
        assert upd.status_code == 200
        body = upd.json()
        assert body["city"] == "Hyderabad"
        assert body["diet"] == diet
        assert body["allergens"] == ["peanut", "sesame"]
        assert body["default_budget_paise"] == 45000

        # Invalid diet / city / budget
        assert client.patch("/api/profile", headers=headers, json={"diet": "keto"}).status_code == 422
        assert client.patch("/api/profile", headers=headers, json={"city": "Atlantis"}).status_code == 422
        assert client.patch("/api/profile", headers=headers, json={"default_budget": -10}).status_code == 422
    finally:
        _cleanup_user_by_email(email)


# ---- Address & Cross-User Isolation Tests ----


def test_addresses_crud_and_cross_user_isolation():
    e1, e2 = _unique_email(), _unique_email()
    try:
        t1 = client.post("/api/auth/signup", json={"name": "U1", "email": e1, "password": "StrongPassword123!"}).json()["access_token"]
        t2 = client.post("/api/auth/signup", json={"name": "U2", "email": e2, "password": "StrongPassword123!"}).json()["access_token"]
        h1 = {"Authorization": f"Bearer {t1}"}
        h2 = {"Authorization": f"Bearer {t2}"}

        created = client.post(
            "/api/addresses",
            headers=h1,
            json={"label": "Home", "address_line": "12 MG Road", "city": "Bengaluru", "is_default": True},
        )
        assert created.status_code == 201
        addr_id = created.json()["id"]

        assert len(client.get("/api/addresses", headers=h1).json()) == 1
        assert len(client.get("/api/addresses", headers=h2).json()) == 0

        # Cross-user access denied
        assert client.patch(f"/api/addresses/{addr_id}", headers=h2, json={"label": "Hacked"}).status_code == 403
        assert client.post(f"/api/addresses/{addr_id}/default", headers=h2).status_code == 403
        assert client.delete(f"/api/addresses/{addr_id}", headers=h2).status_code == 403

        # Owner update & delete
        assert client.patch(f"/api/addresses/{addr_id}", headers=h1, json={"label": "Office"}).status_code == 200
        assert client.delete(f"/api/addresses/{addr_id}", headers=h1).status_code == 204
    finally:
        _cleanup_user_by_email(e1)
        _cleanup_user_by_email(e2)


# ---- Eval Token Tests ----


def test_eval_token_creates_fresh_isolated_users():
    payload = {"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500}
    r1 = client.post("/api/eval/token", json=payload)
    r2 = client.post("/api/eval/token", json=payload)
    assert r1.status_code == 200 and r2.status_code == 200
    assert list(r1.json().keys()) == ["token"]
    assert list(r2.json().keys()) == ["token"]

    t1, t2 = r1.json()["token"], r2.json()["token"]
    u1 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {t1}"}).json()
    u2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {t2}"}).json()
    try:
        assert u1["id"] != u2["id"]
        assert u1["is_eval_user"] is True
        assert u2["is_eval_user"] is True

        p1 = client.get("/api/profile", headers={"Authorization": f"Bearer {t1}"}).json()
        assert p1["diet"] == "veg"
        assert p1["city"] == "Bengaluru"
        assert p1["allergens"] == ["peanut"]
        assert p1["default_budget_paise"] == 50000

        # Invalid profile rejected
        assert client.post("/api/eval/token", json={"diet": "invalid", "allergens": [], "city": "Bengaluru"}).status_code == 422
    finally:
        _cleanup_user_by_id(u1["id"])
        _cleanup_user_by_id(u2["id"])
