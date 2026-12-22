"""Restart-safe persistent order lifecycle simulator.

Transitions:
    PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
Terminal states:
    DELIVERED, CANCELLED

Progression uses persisted `next_transition_at` timestamps in PostgreSQL so
state survives server restarts without losing in-flight orders.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Order, OrderStatusEvent

LIFECYCLE_ORDER = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
TERMINAL_STATES = {"DELIVERED", "CANCELLED"}
CANCELLABLE_STATES = {"PLACED", "ACCEPTED", "PREPARING"}

NEXT_STATUS_MAP: dict[str, str] = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}


def stage_duration_seconds(status_name: str) -> int:
    mapping = {
        "PLACED": settings.sim_placed_seconds,
        "ACCEPTED": settings.sim_accepted_seconds,
        "PREPARING": settings.sim_preparing_seconds,
        "OUT_FOR_DELIVERY": settings.sim_out_for_delivery_seconds,
    }
    return mapping.get(status_name, 0)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def compute_next_transition_at(current_status: str, from_time: datetime | None = None) -> datetime | None:
    if current_status in TERMINAL_STATES:
        return None
    secs = stage_duration_seconds(current_status)
    base = from_time or utcnow()
    return base + timedelta(seconds=secs)


def advance_order_if_due(db: Session, order: Order, now: datetime | None = None) -> bool:
    """Advance an order through all elapsed simulated stages atomically.

    Returns True if at least one transition occurred.
    """
    current_now = now or utcnow()
    changed = False

    while (
        order.status not in TERMINAL_STATES
        and order.next_transition_at is not None
        and order.next_transition_at <= current_now
    ):
        prev = order.status
        nxt = NEXT_STATUS_MAP.get(prev)
        if nxt is None:
            order.next_transition_at = None
            break

        order.status = nxt
        changed = True
        transition_time = order.next_transition_at

        db.add(
            OrderStatusEvent(
                order_id=order.id,
                previous_status=prev,
                new_status=nxt,
                message=f"Simulated transition from {prev} to {nxt}.",
                created_at=transition_time,
            )
        )

        if nxt == "DELIVERED":
            order.delivered_at = transition_time
            order.next_transition_at = None
        else:
            order.next_transition_at = compute_next_transition_at(nxt, from_time=transition_time)

    if changed:
        db.commit()
        db.refresh(order)
    return changed
