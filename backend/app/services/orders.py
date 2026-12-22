"""Order preview, atomic placement, tracking, and cancellation service."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import (
    Cart,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    UserAddress,
    UserProfile,
)
from app.services.cart import _get_or_create_active_cart, _get_or_create_profile, serialize_cart
from app.services.catalogue import paise_to_rupees, resolve_user_location
from app.services.confirmations import (
    create_confirmation,
    hash_token,
    is_high_value,
    issue_high_value_challenge,
)
from app.services.eta import compute_eta
from app.services.guardrails import GuardrailError, validate_budget, validate_dish_for_user
from app.services.order_simulator import (
    CANCELLABLE_STATES,
    NEXT_STATUS_MAP,
    advance_order_if_due,
    compute_next_transition_at,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _address_snapshot(db: Session, user_id: str, city: str) -> tuple[str | None, dict[str, Any]]:
    addr = db.scalar(
        select(UserAddress).where(
            UserAddress.user_id == user_id,
            UserAddress.is_default.is_(True),
        )
    )
    if addr is not None:
        return addr.id, {
            "label": addr.label,
            "address_line": addr.address_line,
            "city": addr.city,
            "lat": addr.lat,
            "lng": addr.lng,
            "used_fallback_location": addr.lat is None or addr.lng is None,
        }
    return None, {
        "label": "City fallback",
        "address_line": f"City center fallback ({city})",
        "city": city,
        "lat": None,
        "lng": None,
        "used_fallback_location": True,
    }


def _build_snapshot(
    cart: Cart,
    serialized: dict[str, Any],
    profile: UserProfile,
    addr_snap: dict[str, Any],
) -> dict[str, Any]:
    return {
        "cart_id": cart.id,
        "cart_version": cart.version,
        "restaurant_id": serialized["restaurant_id"],
        "items": [
            {
                "dish_id": i["dish_id"],
                "quantity": i["quantity"],
                "unit_price_paise": i["unit_price_paise"],
            }
            for i in serialized["items"]
        ],
        "total_paise": serialized["total_paise"],
        "diet": profile.diet,
        "allergens": sorted(list(profile.allergens or [])),
        "city": profile.city,
        "budget_paise": profile.default_budget_paise,
        "address": addr_snap,
    }


def preview_order(db: Session, user_id: str) -> dict[str, Any]:
    profile = _get_or_create_profile(db, user_id)
    cart = _get_or_create_active_cart(db, user_id, lock=True)
    if not cart.items:
        raise GuardrailError("CART_EMPTY", "Your cart is empty.", status.HTTP_400_BAD_REQUEST)

    serialized = serialize_cart(db, cart, profile)
    if not serialized["is_valid"]:
        raise GuardrailError(
            "CART_INVALID",
            "Your cart contains invalid items or exceeds your budget.",
            status.HTTP_400_BAD_REQUEST,
            {
                "invalid_items": serialized["invalid_items"],
                "budget_exceeded": serialized["budget_exceeded"],
            },
        )

    addr_id, addr_snap = _address_snapshot(db, user_id, profile.city)
    snap = _build_snapshot(cart, serialized, profile, addr_snap)
    raw_token, conf = create_confirmation(
        db=db,
        user_id=user_id,
        cart_id=cart.id,
        cart_version=cart.version,
        total_paise=serialized["total_paise"],
        snapshot=snap,
    )
    db.commit()

    eta = serialized["eta"] or {}
    return {
        "confirmation_id": raw_token,
        "expires_at": conf.expires_at.isoformat(),
        "cart_id": cart.id,
        "cart_version": cart.version,
        "restaurant_id": serialized["restaurant_id"],
        "restaurant_name": serialized["restaurant_name"],
        "items": serialized["items"],
        "subtotal_paise": serialized["subtotal_paise"],
        "subtotal_inr": serialized["subtotal_inr"],
        "total_paise": serialized["total_paise"],
        "total_inr": serialized["total_inr"],
        "budget_paise": profile.default_budget_paise,
        "budget_inr": paise_to_rupees(profile.default_budget_paise) if profile.default_budget_paise is not None else None,
        "delivery_address": addr_snap,
        "address_id": addr_id,
        "prep_minutes": eta.get("prep_minutes", 0),
        "estimated_travel_minutes": eta.get("estimated_travel_minutes", 0),
        "delivery_eta_minutes": eta.get("delivery_eta_minutes", 0),
        "requires_additional_confirmation": is_high_value(serialized["total_paise"]),
        "high_value_threshold_paise": settings.high_value_threshold_paise,
        "simulated": True,
    }


def place_order(
    db: Session,
    user_id: str,
    confirmation_id: str | None,
    high_value_challenge_id: str | None = None,
) -> dict[str, Any]:
    if not confirmation_id:
        raise GuardrailError(
            "CONFIRMATION_REQUIRED",
            "A valid confirmation_id from order preview is required.",
            status.HTTP_400_BAD_REQUEST,
        )

    token_digest = hash_token(confirmation_id)
    conf = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.token_hash == token_digest)
        .with_for_update()
    )
    if conf is None:
        raise GuardrailError("CONFIRMATION_INVALID", "Invalid confirmation ID.", status.HTTP_400_BAD_REQUEST)
    if conf.user_id != user_id:
        raise GuardrailError(
            "CONFIRMATION_FORBIDDEN",
            "You do not have permission to use this confirmation ID.",
            status.HTTP_403_FORBIDDEN,
        )
    if conf.state == "consumed":
        raise GuardrailError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been used.",
            status.HTTP_409_CONFLICT,
        )
    if conf.state == "invalidated":
        raise GuardrailError(
            "CONFIRMATION_STALE",
            "This confirmation is no longer valid. Please preview your order again.",
            status.HTTP_409_CONFLICT,
        )
    if conf.expires_at <= utcnow():
        conf.state = "invalidated"
        db.commit()
        raise GuardrailError(
            "CONFIRMATION_EXPIRED",
            "This confirmation has expired. Please preview your order again.",
            status.HTTP_409_CONFLICT,
        )

    profile = _get_or_create_profile(db, user_id)
    cart = _get_or_create_active_cart(db, user_id, lock=True)

    if cart.id != conf.cart_id or cart.version != conf.cart_version or not cart.items:
        conf.state = "invalidated"
        db.commit()
        raise GuardrailError(
            "CONFIRMATION_STALE",
            "Your cart has changed. Preview the updated order before placing it.",
            status.HTTP_409_CONFLICT,
        )

    serialized = serialize_cart(db, cart, profile)
    if not serialized["is_valid"]:
        conf.state = "invalidated"
        db.commit()
        raise GuardrailError(
            "CART_INVALID",
            "Cart no longer passes safety or budget guardrails.",
            status.HTTP_400_BAD_REQUEST,
            {"invalid_items": serialized["invalid_items"]},
        )

    addr_id, addr_snap = _address_snapshot(db, user_id, profile.city)
    current_snap = _build_snapshot(cart, serialized, profile, addr_snap)
    if current_snap != conf.snapshot:
        conf.state = "invalidated"
        db.commit()
        raise GuardrailError(
            "CONFIRMATION_STALE",
            "Order details, prices, address, or profile changed since preview. Please preview again.",
            status.HTTP_409_CONFLICT,
        )

    # High-value two-step challenge protocol (> INR 2,000 / 200000 paise)
    total_paise = serialized["total_paise"]
    if is_high_value(total_paise):
        if conf.state == "pending":
            challenge = issue_high_value_challenge(db, conf)
            db.commit()
            return {
                "status": "HIGH_VALUE_CONFIRMATION_REQUIRED",
                "requires_additional_confirmation": True,
                "high_value_challenge_id": challenge,
                "total_paise": total_paise,
                "total_inr": paise_to_rupees(total_paise),
                "message": (
                    "This order exceeds INR 2,000. Please explicitly confirm again "
                    "using the provided high_value_challenge_id."
                ),
            }
        if conf.state == "awaiting_high_value":
            if (
                not high_value_challenge_id
                or conf.challenge_token_hash != hash_token(high_value_challenge_id)
            ):
                raise GuardrailError(
                    "HIGH_VALUE_CHALLENGE_INVALID",
                    "Invalid or missing high_value_challenge_id.",
                    status.HTTP_400_BAD_REQUEST,
                )

    eta = serialized["eta"] or {}
    now = utcnow()
    order = Order(
        user_id=user_id,
        source_cart_id=cart.id,
        source_cart_version=cart.version,
        restaurant_id=serialized["restaurant_id"],
        address_id=addr_id,
        status="PLACED",
        address_snapshot=addr_snap,
        diet_snapshot=profile.diet,
        allergens_snapshot=list(profile.allergens or []),
        budget_paise_snapshot=profile.default_budget_paise,
        subtotal_paise=serialized["subtotal_paise"],
        total_paise=total_paise,
        prep_minutes=eta.get("prep_minutes", 0),
        travel_minutes=eta.get("estimated_travel_minutes", 0),
        eta_minutes=eta.get("delivery_eta_minutes", 0),
        next_transition_at=compute_next_transition_at("PLACED", from_time=now),
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for item in serialized["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                quantity=item["quantity"],
                unit_price_paise=item["unit_price_paise"],
                line_total_paise=item["line_total_paise"],
                veg_type_snapshot=item["veg_type"],
                jain_friendly_snapshot=item["jain_friendly"],
                allergens_snapshot=item["declared_allergens"],
            )
        )

    db.add(
        OrderStatusEvent(
            order_id=order.id,
            previous_status=None,
            new_status="PLACED",
            message="Simulated order placed successfully.",
            created_at=now,
        )
    )

    conf.order_id = order.id
    conf.state = "consumed"
    conf.confirmed_at = now

    for ci in list(cart.items):
        db.delete(ci)
    cart.version += 1

    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


def serialize_order(db: Session, order: Order) -> dict[str, Any]:
    rest = db.get(Restaurant, order.restaurant_id)
    events = sorted(order.events, key=lambda e: (e.created_at, e.id))
    return {
        "order_id": order.id,
        "status": order.status,
        "next_status": NEXT_STATUS_MAP.get(order.status),
        "cancellable": order.status in CANCELLABLE_STATES,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": rest.name if rest else None,
        "items": [
            {
                "dish_id": i.dish_id,
                "dish_name": i.dish_name,
                "quantity": i.quantity,
                "unit_price_paise": i.unit_price_paise,
                "unit_price_inr": paise_to_rupees(i.unit_price_paise),
                "line_total_paise": i.line_total_paise,
                "line_total_inr": paise_to_rupees(i.line_total_paise),
                "veg_type": i.veg_type_snapshot,
                "jain_friendly": i.jain_friendly_snapshot,
                "declared_allergens": list(i.allergens_snapshot or []),
            }
            for i in order.items
        ],
        "subtotal_paise": order.subtotal_paise,
        "subtotal_inr": paise_to_rupees(order.subtotal_paise),
        "total_paise": order.total_paise,
        "total_inr": paise_to_rupees(order.total_paise),
        "delivery_address": order.address_snapshot,
        "prep_minutes": order.prep_minutes,
        "travel_minutes": order.travel_minutes,
        "eta_minutes": order.eta_minutes,
        "cancelled_at": order.cancelled_at.isoformat() if order.cancelled_at else None,
        "cancellation_reason": order.cancellation_reason,
        "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "history": [
            {
                "previous_status": e.previous_status,
                "status": e.new_status,
                "message": e.message,
                "timestamp": e.created_at.isoformat(),
            }
            for e in events
        ],
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
        "simulated": True,
    }


def _get_owned_order(db: Session, user_id: str, order_id: str, lock: bool = False) -> Order:
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.events))
        .where(Order.id == order_id)
    )
    if lock:
        stmt = stmt.with_for_update()
    order = db.scalar(stmt)
    if order is None:
        raise GuardrailError("ORDER_NOT_FOUND", "Order not found.", status.HTTP_404_NOT_FOUND)
    if order.user_id != user_id:
        raise GuardrailError("FORBIDDEN", "You do not have access to this order.", status.HTTP_403_FORBIDDEN)
    return order


def get_order(db: Session, user_id: str, order_id: str) -> dict[str, Any]:
    order = _get_owned_order(db, user_id, order_id, lock=True)
    advance_order_if_due(db, order)
    return serialize_order(db, order)


def list_orders(db: Session, user_id: str) -> list[dict[str, Any]]:
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.events))
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
    ).all()
    for o in orders:
        advance_order_if_due(db, o)
    return [serialize_order(db, o) for o in orders]


def cancel_order(db: Session, user_id: str, order_id: str, reason: str | None = None) -> dict[str, Any]:
    order = _get_owned_order(db, user_id, order_id, lock=True)
    advance_order_if_due(db, order)

    if order.status == "CANCELLED":
        return serialize_order(db, order)
    if order.status not in CANCELLABLE_STATES:
        raise GuardrailError(
            "ORDER_NOT_CANCELLABLE",
            f"Order cannot be cancelled while in status {order.status}.",
            status.HTTP_409_CONFLICT,
            {"status": order.status},
        )

    prev = order.status
    now = utcnow()
    order.status = "CANCELLED"
    order.cancelled_at = now
    order.cancellation_reason = reason
    order.next_transition_at = None
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            previous_status=prev,
            new_status="CANCELLED",
            message=reason or "Order cancelled by user (simulated, no real refund processed).",
            created_at=now,
        )
    )
    db.commit()
    db.refresh(order)
    return serialize_order(db, order)
