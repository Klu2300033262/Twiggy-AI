"""Transactional cart management service using the centralized guardrail engine.

Commerce policy: single-restaurant active cart.
- Attempting to add a dish from a different restaurant raises RESTAURANT_CONFLICT (409).
- Merging the same dish increments quantity atomically.
- Every material mutation increments cart.version.
- Rejected mutations roll back and never mutate cart state or version.
- Multi-dish ETA uses max(prep_minutes) across items (parallel preparation) + travel time.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Cart, CartItem, Dish, Restaurant, UserProfile
from app.services.catalogue import paise_to_rupees, resolve_user_location
from app.services.eta import compute_eta
from app.services.guardrails import (
    MAX_CART_TOTAL_QUANTITY,
    GuardrailError,
    validate_budget,
    validate_dish_for_user,
    validate_quantity,
)


def _get_or_create_profile(db: Session, user_id: str) -> UserProfile:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    if profile is None:
        profile = UserProfile(
            user_id=user_id,
            city="Bengaluru",
            diet="veg",
            allergens=[],
            allergens_raw=[],
        )
        db.add(profile)
        db.flush()
    return profile


def _get_or_create_active_cart(db: Session, user_id: str, lock: bool = False) -> Cart:
    stmt = (
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.user_id == user_id, Cart.status == "active")
    )
    if lock:
        stmt = stmt.with_for_update()
    cart = db.scalar(stmt)
    if cart is None:
        cart = Cart(user_id=user_id, status="active", version=1)
        db.add(cart)
        db.flush()
        db.refresh(cart)
    return cart


def serialize_cart(db: Session, cart: Cart, profile: UserProfile) -> dict[str, Any]:
    dish_ids = [item.dish_id for item in cart.items]
    dishes_by_id: dict[str, Dish] = {}
    restaurants_by_id: dict[str, Restaurant] = {}
    if dish_ids:
        dishes = db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()
        dishes_by_id = {d.id: d for d in dishes}
        rest_ids = {d.restaurant_id for d in dishes}
        rests = db.scalars(select(Restaurant).where(Restaurant.id.in_(rest_ids))).all()
        restaurants_by_id = {r.id: r for r in rests}

    items_out: list[dict[str, Any]] = []
    invalid_items: list[dict[str, Any]] = []
    subtotal_paise = 0
    total_qty = 0
    max_prep = 0
    cart_restaurant: Restaurant | None = None

    for item in sorted(cart.items, key=lambda i: (i.created_at, i.id)):
        dish = dishes_by_id.get(item.dish_id)
        if dish is None:
            invalid_items.append({"cart_item_id": item.id, "reasons": ["DISH_NOT_FOUND"]})
            continue
        rest = restaurants_by_id[dish.restaurant_id]
        cart_restaurant = rest

        unit_paise = dish.price_paise
        line_paise = unit_paise * item.quantity
        subtotal_paise += line_paise
        total_qty += item.quantity
        max_prep = max(max_prep, dish.prep_minutes)

        failures = validate_dish_for_user(dish, rest, profile)
        reasons = [f.code for f in failures if f.code]
        if reasons:
            invalid_items.append(
                {
                    "cart_item_id": item.id,
                    "dish_id": dish.id,
                    "reasons": reasons,
                }
            )

        items_out.append(
            {
                "id": item.id,
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": dish.restaurant_id,
                "quantity": item.quantity,
                "unit_price_paise": unit_paise,
                "unit_price_inr": paise_to_rupees(unit_paise),
                "line_total_paise": line_paise,
                "line_total_inr": paise_to_rupees(line_paise),
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "declared_allergens": list(dish.allergens or []),
                "prep_minutes": dish.prep_minutes,
                "orderable": len(reasons) == 0,
                "invalid_reasons": reasons,
            }
        )

    eta_out: dict[str, Any] | None = None
    if cart_restaurant is not None and max_prep > 0:
        user_lat, user_lng, used_fallback = resolve_user_location(db, cart.user_id, profile.city)
        eta = compute_eta(
            prep_minutes=max_prep,
            restaurant_lat=cart_restaurant.lat,
            restaurant_lng=cart_restaurant.lng,
            user_lat=user_lat,
            user_lng=user_lng,
            used_fallback_location=used_fallback,
        )
        eta_out = {
            "prep_minutes": eta.prep_minutes,
            "prep_aggregation": "max_parallel_item_prep",
            "estimated_distance_km": eta.estimated_distance_km,
            "estimated_travel_minutes": eta.estimated_travel_minutes,
            "delivery_eta_minutes": eta.delivery_eta_minutes,
            "method": eta.method,
            "used_fallback_location": eta.used_fallback_location,
        }

    budget_paise = profile.default_budget_paise
    budget_ok = validate_budget(subtotal_paise, subtotal_paise, budget_paise).ok
    remaining_paise = (budget_paise - subtotal_paise) if budget_paise is not None else None

    return {
        "cart_id": cart.id,
        "version": cart.version,
        "restaurant_id": cart_restaurant.id if cart_restaurant else None,
        "restaurant_name": cart_restaurant.name if cart_restaurant else None,
        "items": items_out,
        "total_quantity": total_qty,
        "subtotal_paise": subtotal_paise,
        "subtotal_inr": paise_to_rupees(subtotal_paise),
        "total_paise": subtotal_paise,
        "total_inr": paise_to_rupees(subtotal_paise),
        "budget_paise": budget_paise,
        "budget_inr": paise_to_rupees(budget_paise) if budget_paise is not None else None,
        "remaining_budget_paise": remaining_paise,
        "remaining_budget_inr": (
            paise_to_rupees(remaining_paise) if remaining_paise is not None else None
        ),
        "eta": eta_out,
        "is_valid": len(invalid_items) == 0 and budget_ok,
        "invalid_items": invalid_items,
        "budget_exceeded": not budget_ok,
        "updated_at": cart.updated_at.isoformat() if cart.updated_at else None,
    }


def _current_cart_totals(db: Session, cart: Cart) -> tuple[int, int]:
    total_paise = 0
    total_qty = 0
    for item in cart.items:
        dish = db.get(Dish, item.dish_id)
        if dish is not None:
            total_paise += dish.price_paise * item.quantity
            total_qty += item.quantity
    return total_paise, total_qty


def get_cart(db: Session, user_id: str) -> dict[str, Any]:
    profile = _get_or_create_profile(db, user_id)
    cart = _get_or_create_active_cart(db, user_id, lock=False)
    db.commit()
    return serialize_cart(db, cart, profile)


def add_item_to_cart(
    db: Session,
    user_id: str,
    dish_id: str,
    quantity: int,
    extra_excluded_allergens: list[str] | None = None,
    session_budget_inr: Decimal | None = None,
) -> dict[str, Any]:
    qty_check = validate_quantity(quantity)
    if not qty_check.ok:
        raise GuardrailError(qty_check.code or "INVALID_QUANTITY", qty_check.message or "Invalid quantity", status.HTTP_422_UNPROCESSABLE_ENTITY, qty_check.details)

    profile = _get_or_create_profile(db, user_id)
    cart = _get_or_create_active_cart(db, user_id, lock=True)

    dish = db.get(Dish, dish_id)
    if dish is None:
        raise GuardrailError("DISH_NOT_FOUND", f"Dish {dish_id!r} not found.", status.HTTP_404_NOT_FOUND, {"dish_id": dish_id})

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise GuardrailError("DISH_UNAVAILABLE", "Restaurant for this dish not found.", status.HTTP_404_NOT_FOUND)

    # Single-restaurant policy check
    if cart.items:
        existing_dish = db.get(Dish, cart.items[0].dish_id)
        if existing_dish is not None and existing_dish.restaurant_id != dish.restaurant_id:
            raise GuardrailError(
                "RESTAURANT_CONFLICT",
                "Your cart already contains items from another restaurant. Clear or replace your cart first.",
                status.HTTP_409_CONFLICT,
                {
                    "current_restaurant_id": existing_dish.restaurant_id,
                    "requested_restaurant_id": dish.restaurant_id,
                },
            )

    failures = validate_dish_for_user(
        dish,
        restaurant,
        profile,
        extra_excluded_allergens=extra_excluded_allergens,
    )
    if failures:
        first = failures[0]
        raise GuardrailError(
            first.code or "GUARDRAIL_VIOLATION",
            first.message or "Dish violates safety constraints.",
            status.HTTP_400_BAD_REQUEST,
            first.details,
        )

    existing_item = next((i for i in cart.items if i.dish_id == dish.id), None)
    new_item_qty = (existing_item.quantity + quantity) if existing_item else quantity
    merged_qty_check = validate_quantity(new_item_qty)
    if not merged_qty_check.ok:
        raise GuardrailError(merged_qty_check.code or "INVALID_QUANTITY", merged_qty_check.message or "Invalid quantity", status.HTTP_422_UNPROCESSABLE_ENTITY, merged_qty_check.details)

    current_total_paise, current_qty = _current_cart_totals(db, cart)
    if current_qty + quantity > MAX_CART_TOTAL_QUANTITY:
        raise GuardrailError(
            "INVALID_QUANTITY",
            f"Cart cannot exceed {MAX_CART_TOTAL_QUANTITY} total items.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"max_cart_quantity": MAX_CART_TOTAL_QUANTITY},
        )

    proposed_total_paise = current_total_paise + (dish.price_paise * quantity)
    budget_candidates = [b for b in [profile.default_budget_paise] if b is not None]
    if session_budget_inr is not None:
        budget_candidates.append(int((session_budget_inr * 100).quantize(Decimal("1"))))
    effective_budget_paise = min(budget_candidates) if budget_candidates else None

    bcheck = validate_budget(proposed_total_paise, current_total_paise, effective_budget_paise)
    if not bcheck.ok:
        raise GuardrailError(
            bcheck.code or "BUDGET_EXCEEDED",
            bcheck.message or "Cart budget exceeded.",
            status.HTTP_400_BAD_REQUEST,
            bcheck.details,
        )

    if existing_item is not None:
        existing_item.quantity = new_item_qty
        existing_item.unit_price_paise = dish.price_paise
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=quantity,
                unit_price_paise=dish.price_paise,
            )
        )
    cart.version += 1
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart, profile)


def update_cart_item(
    db: Session,
    user_id: str,
    item_id: str,
    quantity: int,
    session_budget_inr: Decimal | None = None,
) -> dict[str, Any]:
    if quantity == 0:
        return remove_cart_item(db, user_id, item_id)

    qty_check = validate_quantity(quantity)
    if not qty_check.ok:
        raise GuardrailError(qty_check.code or "INVALID_QUANTITY", qty_check.message or "Invalid quantity", status.HTTP_422_UNPROCESSABLE_ENTITY, qty_check.details)

    profile = _get_or_create_profile(db, user_id)
    cart = _get_or_create_active_cart(db, user_id, lock=True)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        other = db.get(CartItem, item_id)
        if other is not None:
            raise GuardrailError("FORBIDDEN", "You do not have access to this cart item.", status.HTTP_403_FORBIDDEN)
        raise GuardrailError("CART_ITEM_NOT_FOUND", "Cart item not found.", status.HTTP_404_NOT_FOUND)

    dish = db.get(Dish, item.dish_id)
    rest = db.get(Restaurant, dish.restaurant_id) if dish else None
    if dish is None or rest is None:
        raise GuardrailError("DISH_NOT_FOUND", "Dish no longer exists.", status.HTTP_404_NOT_FOUND)

    failures = validate_dish_for_user(dish, rest, profile)
    if failures:
        first = failures[0]
        raise GuardrailError(first.code or "GUARDRAIL_VIOLATION", first.message or "Dish violates safety rules.", status.HTTP_400_BAD_REQUEST, first.details)

    current_total_paise, _ = _current_cart_totals(db, cart)
    proposed_total_paise = current_total_paise - (dish.price_paise * item.quantity) + (dish.price_paise * quantity)
    budget_candidates = [b for b in [profile.default_budget_paise] if b is not None]
    if session_budget_inr is not None:
        budget_candidates.append(int((session_budget_inr * 100).quantize(Decimal("1"))))
    effective_budget_paise = min(budget_candidates) if budget_candidates else None
    bcheck = validate_budget(proposed_total_paise, current_total_paise, effective_budget_paise)
    if not bcheck.ok:
        raise GuardrailError(bcheck.code or "BUDGET_EXCEEDED", bcheck.message or "Cart budget exceeded.", status.HTTP_400_BAD_REQUEST, bcheck.details)

    item.quantity = quantity
    item.unit_price_paise = dish.price_paise
    cart.version += 1
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart, profile)


def remove_cart_item(db: Session, user_id: str, item_id: str) -> dict[str, Any]:
    profile = _get_or_create_profile(db, user_id)
    cart = _get_or_create_active_cart(db, user_id, lock=True)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        other = db.get(CartItem, item_id)
        if other is not None:
            raise GuardrailError("FORBIDDEN", "You do not have access to this cart item.", status.HTTP_403_FORBIDDEN)
        raise GuardrailError("CART_ITEM_NOT_FOUND", "Cart item not found.", status.HTTP_404_NOT_FOUND)

    db.delete(item)
    cart.version += 1
    db.commit()
    db.refresh(cart)
    return serialize_cart(db, cart, profile)


def clear_cart(db: Session, user_id: str) -> dict[str, Any]:
    profile = _get_or_create_profile(db, user_id)
    cart = _get_or_create_active_cart(db, user_id, lock=True)
    if cart.items:
        for item in list(cart.items):
            db.delete(item)
        cart.version += 1
        db.commit()
        db.refresh(cart)
    else:
        db.commit()
    return serialize_cart(db, cart, profile)
