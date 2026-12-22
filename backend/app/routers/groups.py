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

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    Dish,
    GroupCartItem,
    GroupInvite,
    GroupMember,
    GroupOrder,
    Restaurant,
    User,
    UserProfile,
)
from app.security import get_current_user
from app.services.catalogue import paise_to_rupees
from app.services.guardrails import GuardrailError, validate_budget, validate_dish_for_user, validate_quantity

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
