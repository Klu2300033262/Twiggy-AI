"""Authenticated remote MCP server for Twiggy Genie.

Uses the official Python MCP SDK (FastMCP) with stateless Streamable HTTP
transport mounted at exact path `/mcp`.

Every request is authenticated by `MCPAuthMiddleware`, which validates the
`Authorization: Bearer <jwt>` header using the exact same JWT system as the
REST API and `POST /api/eval/token`, and binds the authenticated `user_id` to
a request-scoped `ContextVar`. Never accepts `user_id` as a tool argument.
"""

from __future__ import annotations

import contextvars
import json
import logging
import time
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.database import SessionLocal
from app.models import User, UserProfile
from app.security import decode_access_token
from app.services.cart import (
    add_item_to_cart,
    clear_cart,
    get_cart,
    remove_cart_item,
    update_cart_item,
)
from app.services.catalogue import SearchParams, get_restaurant_menu, search_catalogue
from app.services.guardrails import GuardrailError
from app.services.orders import cancel_order as svc_cancel_order
from app.services.orders import get_order as svc_get_order
from app.services.orders import place_order as svc_place_order
from app.services.orders import preview_order as svc_preview_order

logger = logging.getLogger("twiggy_genie.mcp")

_current_user_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "mcp_current_user_id", default=None
)

mcp = MCPServer(name="Twiggy Genie Commerce MCP")


def _require_user_id() -> str:
    uid = _current_user_id.get()
    if not uid:
        raise GuardrailError("UNAUTHORIZED", "Authentication required.", 401)
    return uid


def _get_or_create_profile(db, user_id: str) -> UserProfile:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if profile is None:
        profile = UserProfile(
            user_id=user_id,
            city="Bengaluru",
            diet="veg",
            allergens=[],
            allergens_raw=[],
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _run_tool(tool_name: str, fn) -> dict[str, Any]:
    start = time.monotonic()
    uid = _current_user_id.get()
    try:
        result = fn()
        duration_ms = round((time.monotonic() - start) * 1000, 1)
        logger.info("mcp_tool=%s ok=true duration_ms=%s", tool_name, duration_ms)
        return {"ok": True, "data": result}
    except GuardrailError as exc:
        duration_ms = round((time.monotonic() - start) * 1000, 1)
        logger.info("mcp_tool=%s ok=false code=%s duration_ms=%s", tool_name, exc.code, duration_ms)
        return {
            "ok": False,
            "error": {
                "code": exc.code,
                "message": exc.detail["error"]["message"] if isinstance(exc.detail, dict) and "error" in exc.detail else str(exc.detail),
                "details": exc.error_details,
            },
        }
    except ValueError as exc:
        duration_ms = round((time.monotonic() - start) * 1000, 1)
        logger.info("mcp_tool=%s ok=false code=VALIDATION_ERROR duration_ms=%s", tool_name, duration_ms)
        return {
            "ok": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": str(exc),
                "details": {},
            },
        }
    except Exception:
        duration_ms = round((time.monotonic() - start) * 1000, 1)
        logger.exception("mcp_tool=%s ok=false user_present=%s duration_ms=%s", tool_name, bool(uid), duration_ms)
        return {
            "ok": False,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected server error occurred.",
                "details": {},
            },
        }


# ---------------------------------------------------------------------------
# 8 Mandatory MCP Tools
# ---------------------------------------------------------------------------


@mcp.tool(
    name="search_restaurants",
    description=(
        "Search restaurants and eligible dishes matching all active dietary, allergen, "
        "price, spice, and ETA constraints simultaneously. Read-only. Raw untrusted "
        "restaurant descriptions are omitted. Never weakens the user's stored profile."
    ),
)
def search_restaurants(
    query: str | None = None,
    restaurant_name: str | None = None,
    dish_name: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    exclude_allergens: list[str] | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    max_budget: float | None = None,
    min_restaurant_rating: float | None = None,
    min_dish_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta: int | None = None,
    sort: str = "relevance",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            profile = _get_or_create_profile(db, uid)
            params = SearchParams(
                q=query,
                restaurant_name=restaurant_name,
                dish_name=dish_name,
                city=city,
                cuisine=cuisine,
                diet=diet,
                jain_only=jain_only,
                exclude_allergens=exclude_allergens,
                min_price=Decimal(str(min_price)) if min_price is not None else None,
                max_price=Decimal(str(max_price)) if max_price is not None else None,
                max_budget=Decimal(str(max_budget)) if max_budget is not None else None,
                min_restaurant_rating=min_restaurant_rating,
                min_dish_rating=min_dish_rating,
                min_spice=min_spice,
                max_spice=max_spice,
                max_eta=max_eta,
                include_closed=False,
                sort=sort,
                page=page,
                page_size=min(max(page_size, 1), 50),
            )
            return search_catalogue(db, profile, uid, params)
        finally:
            db.close()

    return _run_tool("search_restaurants", _exec)


@mcp.tool(
    name="get_menu",
    description=(
        "Retrieve the menu for a specific restaurant_id. Read-only. Clearly separates "
        "eligible items from ineligible items and marks closed restaurants as not orderable."
    ),
)
def get_menu(restaurant_id: str, include_ineligible: bool = False) -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            profile = _get_or_create_profile(db, uid)
            result = get_restaurant_menu(
                db=db,
                restaurant_id=restaurant_id,
                profile=profile,
                user_id=uid,
                include_ineligible=include_ineligible,
            )
            if result is None:
                raise GuardrailError("RESTAURANT_NOT_FOUND", f"Restaurant {restaurant_id!r} not found.", 404)
            return result
        finally:
            db.close()

    return _run_tool("get_menu", _exec)


@mcp.tool(
    name="add_to_cart",
    description=(
        "Add a dish to the authenticated user's cart (or optionally perform set_quantity, "
        "remove, or clear). Enforces all backend safety, dietary, allergen, availability, "
        "city, budget, and single-restaurant guardrails. Does not place an order."
    ),
)
def add_to_cart(
    dish_id: str = "",
    quantity: int = 1,
    operation: str = "add",
    cart_item_id: str | None = None,
    session_budget: float | None = None,
) -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            op = operation.strip().lower()
            s_budget = Decimal(str(session_budget)) if session_budget is not None else None
            if op == "add":
                return add_item_to_cart(db, uid, dish_id, quantity, session_budget_inr=s_budget)
            if op == "set_quantity":
                if not cart_item_id:
                    raise GuardrailError("CART_ITEM_NOT_FOUND", "cart_item_id is required for set_quantity.", 400)
                return update_cart_item(db, uid, cart_item_id, quantity, session_budget_inr=s_budget)
            if op == "remove":
                if not cart_item_id:
                    raise GuardrailError("CART_ITEM_NOT_FOUND", "cart_item_id is required for remove.", 400)
                return remove_cart_item(db, uid, cart_item_id)
            if op == "clear":
                return clear_cart(db, uid)
            raise GuardrailError("VALIDATION_ERROR", f"Unsupported operation {operation!r}.", 400)
        finally:
            db.close()

    return _run_tool("add_to_cart", _exec)


@mcp.tool(
    name="view_cart",
    description="View the authenticated user's active cart, totals, budget, ETA, and validation status. Read-only.",
)
def view_cart() -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            return get_cart(db, uid)
        finally:
            db.close()

    return _run_tool("view_cart", _exec)


@mcp.tool(
    name="preview_order",
    description=(
        "This tool only previews an order. It does not place an order. "
        "It creates a short-lived, single-use confirmation_id bound to the exact cart snapshot. "
        "The assistant must present the preview to the user and wait for explicit confirmation "
        "before calling place_order."
    ),
)
def preview_order() -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            return svc_preview_order(db, uid)
        finally:
            db.close()

    return _run_tool("preview_order", _exec)


@mcp.tool(
    name="place_order",
    description=(
        "Place a simulated order using a valid single-use confirmation_id from preview_order. "
        "For orders above INR 2,000, the first call returns HIGH_VALUE_CONFIRMATION_REQUIRED "
        "with a high_value_challenge_id and does NOT place an order; the assistant must wait "
        "for a separate explicit user confirmation before calling again with high_value_challenge_id."
    ),
)
def place_order(
    confirmation_id: str,
    high_value_challenge_id: str | None = None,
) -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            return svc_place_order(db, uid, confirmation_id, high_value_challenge_id)
        finally:
            db.close()

    return _run_tool("place_order", _exec)


@mcp.tool(
    name="track_order",
    description=(
        "Track an order owned by the authenticated user. Read-only. Advances due simulated "
        "lifecycle stages (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED)."
    ),
)
def track_order(order_id: str) -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            return svc_get_order(db, uid, order_id)
        finally:
            db.close()

    return _run_tool("track_order", _exec)


@mcp.tool(
    name="cancel_order",
    description=(
        "Cancel an order owned by the authenticated user if it has not reached OUT_FOR_DELIVERY. "
        "Simulated order only; no real payment or refund is processed."
    ),
)
def cancel_order(order_id: str, reason: str | None = None) -> dict[str, Any]:
    def _exec():
        uid = _require_user_id()
        db = SessionLocal()
        try:
            return svc_cancel_order(db, uid, order_id, reason=reason)
        finally:
            db.close()

    return _run_tool("cancel_order", _exec)


class MCPAuthMiddleware:
    """ASGI middleware enforcing Bearer JWT auth on every `/mcp` request."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            resp = JSONResponse(
                {"error": {"code": "UNAUTHORIZED", "message": "Authorization Bearer token required."}},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        token = auth_header[7:].strip()
        try:
            payload = decode_access_token(token)
        except HTTPException as exc:
            resp = JSONResponse(
                {"error": {"code": "UNAUTHORIZED", "message": str(exc.detail)}},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        user_id = payload.get("sub")
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
        finally:
            db.close()

        if user is None:
            resp = JSONResponse(
                {"error": {"code": "UNAUTHORIZED", "message": "Authenticated user not found."}},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        ctx_token = _current_user_id.set(user.id)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_user_id.reset(ctx_token)


def get_mcp_asgi_app() -> ASGIApp:
    # Authentication is enforced by MCPAuthMiddleware (Bearer JWT).
    # Disable localhost-only DNS rebinding Host header restriction so
    # production hosts (e.g. *.onrender.com) do not return 421 Invalid Host header.
    return MCPAuthMiddleware(
        mcp.streamable_http_app(
            stateless_http=True,
            streamable_http_path="/",
            transport_security=TransportSecuritySettings(
                enable_dns_rebinding_protection=False,
            ),
        )
    )
