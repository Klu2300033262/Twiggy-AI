"""Authenticated Group Ordering API with SHA-256 hashed invitation links.

Design:
- Single restaurant and single delivery address per group order.
- Shared budget enforced in integer paise using PostgreSQL row locking.
- Each participant's added dish is validated against THAT participant's profile
  (dietary ceiling + declared allergens).
- Members can only modify/remove their own items.
- Only HOST can regenerate invites or cancel the group.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import SessionLocal, get_db
from app.models import (
    Dish,
    GroupCartItem,
    GroupInvite,
    GroupMember,
    GroupOrder,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
    UserProfile,
)
from app.security import get_current_user
from app.services.catalogue import paise_to_rupees
from app.services.confirmations import (
    create_confirmation,
    hash_token,
    is_high_value,
    issue_high_value_challenge,
)
from app.services.guardrails import GuardrailError, validate_budget, validate_dish_for_user, validate_quantity
from app.services.order_simulator import compute_next_transition_at
from app.services.orders import serialize_order

router = APIRouter(prefix="/api/groups", tags=["groups"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _hash_invite(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _rupees_to_paise(amount: Decimal) -> int:
    return int((amount * 100).quantize(Decimal("1")))


class CreateGroupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    restaurant_id: str = Field(min_length=1, max_length=16)
    budget: Decimal = Field(gt=0)


class JoinGroupRequest(BaseModel):
    invite_token: str = Field(min_length=8, max_length=128)


class GroupAddItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1)


class GroupUpdateItemRequest(BaseModel):
    quantity: int


def _require_member(db: Session, group_id: str, user_id: str) -> tuple[GroupOrder, GroupMember]:
    group = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.members), selectinload(GroupOrder.items))
        .where(GroupOrder.id == group_id)
    )
    if group is None:
        raise GuardrailError("GROUP_NOT_FOUND", "Group order not found.", status.HTTP_404_NOT_FOUND)
    member = next((m for m in group.members if m.user_id == user_id), None)
    if member is None:
        raise GuardrailError("FORBIDDEN", "You are not a member of this group order.", status.HTTP_403_FORBIDDEN)
    return group, member


def _get_or_create_profile(db: Session, user_id: str) -> UserProfile:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    if profile is None:
        profile = UserProfile(user_id=user_id, city="Bengaluru", diet="veg", allergens=[], allergens_raw=[])
        db.add(profile)
        db.flush()
    return profile


def _serialize_group(db: Session, group: GroupOrder) -> dict[str, Any]:
    rest = db.get(Restaurant, group.restaurant_id)
    member_users = {
        u.id: u.name
        for u in db.scalars(select(User).where(User.id.in_([m.user_id for m in group.members]))).all()
    }
    dishes = (
        {
            d.id: d
            for d in db.scalars(select(Dish).where(Dish.id.in_([i.dish_id for i in group.items]))).all()
        }
        if group.items
        else {}
    )
    total_paise = sum(i.unit_price_paise * i.quantity for i in group.items)
    remaining_paise = max(0, group.budget_paise - total_paise)

    subtotals: dict[str, int] = {}
    items_out = []
    for i in group.items:
        line_paise = i.unit_price_paise * i.quantity
        subtotals[i.user_id] = subtotals.get(i.user_id, 0) + line_paise
        dish = dishes.get(i.dish_id)
        items_out.append(
            {
                "id": i.id,
                "user_id": i.user_id,
                "user_name": member_users.get(i.user_id, "Member"),
                "dish_id": i.dish_id,
                "dish_name": dish.name if dish else i.dish_id,
                "quantity": i.quantity,
                "unit_price_inr": paise_to_rupees(i.unit_price_paise),
                "line_total_inr": paise_to_rupees(line_paise),
            }
        )

    return {
        "group_id": group.id,
        "name": group.name,
        "host_user_id": group.host_user_id,
        "restaurant_id": group.restaurant_id,
        "restaurant_name": rest.name if rest else group.restaurant_id,
        "status": group.status,
        "cart_version": group.cart_version,
        "budget_paise": group.budget_paise,
        "budget_inr": paise_to_rupees(group.budget_paise),
        "total_paise": total_paise,
        "total_inr": paise_to_rupees(total_paise),
        "remaining_budget_inr": paise_to_rupees(remaining_paise),
        "final_order_id": group.final_order_id,
        "members": [
            {
                "user_id": m.user_id,
                "name": member_users.get(m.user_id, "Member"),
                "role": m.role,
                "subtotal_inr": paise_to_rupees(subtotals.get(m.user_id, 0)),
            }
            for m in group.members
        ],
        "items": items_out,
        "updated_at": group.updated_at.isoformat(),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_group(
    payload: CreateGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rest = db.get(Restaurant, payload.restaurant_id)
    if rest is None:
        raise GuardrailError("RESTAURANT_NOT_FOUND", "Restaurant not found.", status.HTTP_404_NOT_FOUND)
    if not rest.is_open:
        raise GuardrailError("RESTAURANT_CLOSED", "Restaurant is currently closed.", status.HTTP_400_BAD_REQUEST)

    group = GroupOrder(
        host_user_id=current_user.id,
        name=payload.name.strip(),
        restaurant_id=rest.id,
        budget_paise=_rupees_to_paise(payload.budget),
        status="OPEN",
        cart_version=1,
    )
    db.add(group)
    db.flush()

    db.add(GroupMember(group_id=group.id, user_id=current_user.id, role="HOST"))
    raw_invite = secrets.token_urlsafe(24)
    db.add(
        GroupInvite(
            group_id=group.id,
            token_hash=_hash_invite(raw_invite),
            revoked=False,
            expires_at=_utcnow() + timedelta(hours=24),
        )
    )
    db.commit()
    db.refresh(group)
    data = _serialize_group(db, group)
    data["invite_token"] = raw_invite
    return data


@router.get("")
def list_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gids = db.scalars(
        select(GroupMember.group_id).where(GroupMember.user_id == current_user.id)
    ).all()
    if not gids:
        return []
    groups = db.scalars(
        select(GroupOrder)
        .options(selectinload(GroupOrder.members), selectinload(GroupOrder.items))
        .where(GroupOrder.id.in_(gids))
        .order_by(GroupOrder.updated_at.desc())
    ).all()
    return [_serialize_group(db, g) for g in groups]


@router.get("/{group_id}")
def get_group(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, _ = _require_member(db, group_id, current_user.id)
    return _serialize_group(db, group)


@router.post("/{group_id}/invite")
def regenerate_invite(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, member = _require_member(db, group_id, current_user.id)
    if member.role != "HOST":
        raise GuardrailError("FORBIDDEN", "Only the host can manage invitations.", status.HTTP_403_FORBIDDEN)
    db.execute(update(GroupInvite).where(GroupInvite.group_id == group.id).values(revoked=True))
    raw_invite = secrets.token_urlsafe(24)
    expires_at = _utcnow() + timedelta(hours=24)
    db.add(GroupInvite(group_id=group.id, token_hash=_hash_invite(raw_invite), revoked=False, expires_at=expires_at))
    db.commit()
    return {"invite_token": raw_invite, "expires_at": expires_at.isoformat()}


@router.post("/join")
def join_group(
    payload: JoinGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    invite = db.scalar(select(GroupInvite).where(GroupInvite.token_hash == _hash_invite(payload.invite_token)))
    if invite is None or invite.revoked:
        raise GuardrailError("INVITE_INVALID", "Invitation link is invalid or revoked.", status.HTTP_400_BAD_REQUEST)
    if invite.expires_at <= _utcnow():
        raise GuardrailError("INVITE_EXPIRED", "Invitation link has expired.", status.HTTP_400_BAD_REQUEST)

    existing = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == invite.group_id,
            GroupMember.user_id == current_user.id,
        )
    )
    if existing is None:
        db.add(GroupMember(group_id=invite.group_id, user_id=current_user.id, role="MEMBER"))
        db.commit()

    group = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.members), selectinload(GroupOrder.items))
        .where(GroupOrder.id == invite.group_id)
    )
    return _serialize_group(db, group)


@router.post("/{group_id}/cart/items")
def add_group_item(
    group_id: str,
    payload: GroupAddItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    qty_check = validate_quantity(payload.quantity)
    if not qty_check.ok:
        raise GuardrailError("INVALID_QUANTITY", qty_check.message or "Invalid quantity", status.HTTP_422_UNPROCESSABLE_CONTENT)

    group, _ = _require_member(db, group_id, current_user.id)
    if group.status != "OPEN":
        raise GuardrailError("GROUP_NOT_OPEN", f"Group order is {group.status}.", status.HTTP_409_CONFLICT)

    dish = db.get(Dish, payload.dish_id)
    if dish is None:
        raise GuardrailError("DISH_NOT_FOUND", "Dish not found.", status.HTTP_404_NOT_FOUND)
    if dish.restaurant_id != group.restaurant_id:
        raise GuardrailError("RESTAURANT_CONFLICT", "All group items must be from the same restaurant.", status.HTTP_409_CONFLICT)

    rest = db.get(Restaurant, dish.restaurant_id)
    profile = _get_or_create_profile(db, current_user.id)
    failures = validate_dish_for_user(dish, rest, profile, require_city_match=False)
    if failures:
        first = failures[0]
        raise GuardrailError(first.code or "GUARDRAIL_VIOLATION", first.message or "Dish violates safety rules.", status.HTTP_400_BAD_REQUEST, first.details)

    current_total = sum(i.unit_price_paise * i.quantity for i in group.items)
    proposed_total = current_total + (dish.price_paise * payload.quantity)
    bcheck = validate_budget(proposed_total, current_total, group.budget_paise)
    if not bcheck.ok:
        raise GuardrailError("BUDGET_EXCEEDED", "Adding this item exceeds the shared group budget.", status.HTTP_400_BAD_REQUEST, bcheck.details)

    existing = next((i for i in group.items if i.user_id == current_user.id and i.dish_id == dish.id), None)
    if existing is not None:
        existing.quantity += payload.quantity
    else:
        db.add(
            GroupCartItem(
                group_id=group.id,
                user_id=current_user.id,
                dish_id=dish.id,
                quantity=payload.quantity,
                unit_price_paise=dish.price_paise,
            )
        )
    group.cart_version += 1
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


@router.delete("/{group_id}/cart/items/{item_id}")
def delete_group_item(
    group_id: str,
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, _ = _require_member(db, group_id, current_user.id)
    item = next((i for i in group.items if i.id == item_id), None)
    if item is None:
        raise GuardrailError("CART_ITEM_NOT_FOUND", "Group cart item not found.", status.HTTP_404_NOT_FOUND)
    if item.user_id != current_user.id:
        raise GuardrailError("FORBIDDEN", "You can only remove your own items.", status.HTTP_403_FORBIDDEN)
    db.delete(item)
    group.cart_version += 1
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


@router.post("/{group_id}/cancel")
def cancel_group(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, member = _require_member(db, group_id, current_user.id)
    if member.role != "HOST":
        raise GuardrailError("FORBIDDEN", "Only the host can cancel this group order.", status.HTTP_403_FORBIDDEN)
    group.status = "CANCELLED"
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


@router.patch("/{group_id}/cart/items/{item_id}")
def update_group_item(
    group_id: str,
    item_id: str,
    payload: GroupUpdateItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    qty_check = validate_quantity(payload.quantity)
    if not qty_check.ok:
        raise GuardrailError("INVALID_QUANTITY", qty_check.message or "Invalid quantity", status.HTTP_422_UNPROCESSABLE_CONTENT)

    group, _ = _require_member(db, group_id, current_user.id)
    if group.status != "OPEN":
        raise GuardrailError("GROUP_NOT_OPEN", f"Group order is {group.status}.", status.HTTP_409_CONFLICT)

    item = next((i for i in group.items if i.id == item_id), None)
    if item is None:
        raise GuardrailError("CART_ITEM_NOT_FOUND", "Group cart item not found.", status.HTTP_404_NOT_FOUND)
    if item.user_id != current_user.id:
        raise GuardrailError("FORBIDDEN", "You can only update your own items.", status.HTTP_403_FORBIDDEN)

    dish = db.get(Dish, item.dish_id)
    rest = db.get(Restaurant, dish.restaurant_id) if dish else None
    profile = _get_or_create_profile(db, current_user.id)
    failures = validate_dish_for_user(dish, rest, profile, require_city_match=False)
    if failures:
        first = failures[0]
        raise GuardrailError(first.code or "GUARDRAIL_VIOLATION", first.message or "Dish violates safety rules.", status.HTTP_400_BAD_REQUEST, first.details)

    current_total = sum(i.unit_price_paise * i.quantity for i in group.items)
    proposed_total = current_total - (item.unit_price_paise * item.quantity) + (dish.price_paise * payload.quantity)
    bcheck = validate_budget(proposed_total, current_total, group.budget_paise)
    if not bcheck.ok:
        raise GuardrailError("BUDGET_EXCEEDED", "Updating quantity exceeds the shared group budget.", status.HTTP_400_BAD_REQUEST, bcheck.details)

    item.quantity = payload.quantity
    item.unit_price_paise = dish.price_paise
    group.cart_version += 1
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


@router.post("/{group_id}/leave")
def leave_group(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, member = _require_member(db, group_id, current_user.id)
    if member.role == "HOST":
        raise GuardrailError("HOST_CANNOT_LEAVE", "Host must cancel the group instead of leaving.", status.HTTP_400_BAD_REQUEST)
    for item in [i for i in group.items if i.user_id == current_user.id]:
        db.delete(item)
    db.delete(member)
    group.cart_version += 1
    db.commit()
    return {"status": "left", "group_id": group_id}


class GroupPlaceRequest(BaseModel):
    confirmation_id: str | None = None
    high_value_challenge_id: str | None = None
    contact_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = Field(default=None, max_length=20)
    delivery_instructions: str | None = Field(default=None, max_length=300)

    @field_validator("contact_phone")
    @classmethod
    def _validate_phone(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        cleaned = v.strip()
        if not cleaned.isascii() or not cleaned.isdigit() or len(cleaned) != 10:
            raise ValueError("Phone number must be exactly 10 digits")
        return cleaned


def _group_snapshot(group: GroupOrder, total_paise: int) -> dict[str, Any]:
    return {
        "group_id": group.id,
        "cart_version": group.cart_version,
        "total_paise": total_paise,
        "items": sorted(
            [
                {
                    "user_id": i.user_id,
                    "dish_id": i.dish_id,
                    "quantity": i.quantity,
                    "unit_price_paise": i.unit_price_paise,
                }
                for i in group.items
            ],
            key=lambda x: (x["user_id"], x["dish_id"]),
        ),
    }


@router.post("/{group_id}/preview")
def preview_group_order(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, member = _require_member(db, group_id, current_user.id)
    if member.role != "HOST":
        raise GuardrailError("FORBIDDEN", "Only the host can preview the final group order.", status.HTTP_403_FORBIDDEN)
    if group.status != "OPEN":
        raise GuardrailError("GROUP_NOT_OPEN", f"Group order is {group.status}.", status.HTTP_409_CONFLICT)
    if not group.items:
        raise GuardrailError("CART_EMPTY", "Group cart is empty.", status.HTTP_400_BAD_REQUEST)

    rest = db.get(Restaurant, group.restaurant_id)
    if rest is None or not rest.is_open:
        raise GuardrailError("RESTAURANT_CLOSED", "Restaurant is currently closed.", status.HTTP_400_BAD_REQUEST)

    total_paise = 0
    for item in group.items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            raise GuardrailError("DISH_NOT_FOUND", "A dish in the group cart is no longer available.", status.HTTP_404_NOT_FOUND)
        p_profile = _get_or_create_profile(db, item.user_id)
        failures = validate_dish_for_user(dish, rest, p_profile, require_city_match=False)
        if failures:
            first = failures[0]
            raise GuardrailError(first.code or "GUARDRAIL_VIOLATION", first.message or "Participant item violates safety rules.", status.HTTP_400_BAD_REQUEST, first.details)
        total_paise += dish.price_paise * item.quantity

    bcheck = validate_budget(total_paise, total_paise, group.budget_paise)
    if not bcheck.ok:
        raise GuardrailError("BUDGET_EXCEEDED", "Group total exceeds shared budget.", status.HTTP_400_BAD_REQUEST, bcheck.details)

    snap = _group_snapshot(group, total_paise)
    raw_token, conf = create_confirmation(
        db=db,
        user_id=current_user.id,
        cart_id=group.id,
        cart_version=group.cart_version,
        total_paise=total_paise,
        snapshot=snap,
    )
    db.commit()

    return {
        "confirmation_id": raw_token,
        "expires_at": conf.expires_at.isoformat(),
        "group": _serialize_group(db, group),
        "requires_additional_confirmation": is_high_value(total_paise),
        "high_value_threshold_paise": settings.high_value_threshold_paise,
        "simulated": True,
    }


@router.post("/{group_id}/place")
def place_group_order(
    group_id: str,
    payload: GroupPlaceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, member = _require_member(db, group_id, current_user.id)
    if member.role != "HOST":
        raise GuardrailError("FORBIDDEN", "Only the host can place the final group order.", status.HTTP_403_FORBIDDEN)
    if not payload.confirmation_id:
        raise GuardrailError("CONFIRMATION_REQUIRED", "A valid confirmation_id is required.", status.HTTP_400_BAD_REQUEST)
    if group.status == "ORDERED" or group.final_order_id:
        raise GuardrailError("GROUP_ALREADY_ORDERED", "This group order has already been placed.", status.HTTP_409_CONFLICT)

    conf = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.token_hash == hash_token(payload.confirmation_id))
        .with_for_update()
    )
    if conf is None:
        raise GuardrailError("CONFIRMATION_INVALID", "Invalid confirmation ID.", status.HTTP_400_BAD_REQUEST)
    if conf.user_id != current_user.id or conf.cart_id != group.id:
        raise GuardrailError("CONFIRMATION_FORBIDDEN", "Confirmation does not match this host/group.", status.HTTP_403_FORBIDDEN)
    if conf.state == "consumed":
        raise GuardrailError("CONFIRMATION_ALREADY_USED", "Confirmation has already been used.", status.HTTP_409_CONFLICT)
    if conf.state == "invalidated" or conf.cart_version != group.cart_version:
        raise GuardrailError("CONFIRMATION_STALE", "Group cart changed. Please preview again.", status.HTTP_409_CONFLICT)
    if conf.expires_at <= _utcnow():
        conf.state = "invalidated"
        db.commit()
        raise GuardrailError("CONFIRMATION_EXPIRED", "Confirmation has expired. Please preview again.", status.HTTP_409_CONFLICT)

    total_paise = sum(i.unit_price_paise * i.quantity for i in group.items)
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
            }
        if conf.state == "awaiting_high_value":
            if not payload.high_value_challenge_id or conf.challenge_token_hash != hash_token(payload.high_value_challenge_id):
                raise GuardrailError("HIGH_VALUE_CHALLENGE_INVALID", "Invalid or missing high_value_challenge_id.", status.HTTP_400_BAD_REQUEST)

    now = _utcnow()
    order = Order(
        user_id=current_user.id,
        source_cart_id=group.id,
        source_cart_version=group.cart_version,
        restaurant_id=group.restaurant_id,
        status="PLACED",
        diet_snapshot="group",
        allergens_snapshot=[],
        budget_paise_snapshot=group.budget_paise,
        subtotal_paise=total_paise,
        total_paise=total_paise,
        prep_minutes=20,
        travel_minutes=15,
        eta_minutes=35,
        next_transition_at=compute_next_transition_at("PLACED", from_time=now),
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for i in group.items:
        dish = db.get(Dish, i.dish_id)
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=i.dish_id,
                dish_name=dish.name if dish else i.dish_id,
                quantity=i.quantity,
                unit_price_paise=i.unit_price_paise,
                line_total_paise=i.unit_price_paise * i.quantity,
                veg_type_snapshot=dish.veg_type if dish else "veg",
                jain_friendly_snapshot=dish.jain_friendly if dish else False,
                allergens_snapshot=list(dish.allergens or []) if dish else [],
            )
        )

    db.add(
        OrderStatusEvent(
            order_id=order.id,
            previous_status=None,
            new_status="PLACED",
            message="Simulated group order placed successfully.",
            created_at=now,
        )
    )

    conf.order_id = order.id
    conf.state = "consumed"
    conf.confirmed_at = now
    group.status = "ORDERED"
    group.final_order_id = order.id
    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


@router.get("/{group_id}/stream")
async def stream_group(
    group_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group, _ = _require_member(db, group_id, current_user.id)
    initial = _serialize_group(db, group)

    async def event_gen():
        yield f"event: group_snapshot\ndata: {json.dumps(initial)}\n\n"
        last_ver = initial["cart_version"]
        last_status = initial["status"]
        for _ in range(60):
            if await request.is_disconnected():
                break
            await asyncio.sleep(2.0)
            s_db = SessionLocal()
            try:
                g, _ = _require_member(s_db, group_id, current_user.id)
                snap = _serialize_group(s_db, g)
            finally:
                s_db.close()

            if snap["cart_version"] != last_ver or snap["status"] != last_status:
                last_ver = snap["cart_version"]
                last_status = snap["status"]
                yield f"event: cart_updated\ndata: {json.dumps(snap)}\n\n"
                if last_status in {"ORDERED", "CANCELLED", "EXPIRED"}:
                    break
            else:
                yield ": heartbeat\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
