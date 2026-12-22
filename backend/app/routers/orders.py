import asyncio
import json
import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import User
from app.security import get_current_user
from app.services.order_simulator import TERMINAL_STATES
from app.services.orders import cancel_order, get_order, list_orders, place_order, preview_order

router = APIRouter(prefix="/api/orders", tags=["orders"])


class PlaceOrderRequest(BaseModel):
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
        if not re.fullmatch(r"[0-9]{10}", cleaned):
            raise ValueError("Phone number must be exactly 10 digits")
        return cleaned


class CancelOrderRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


@router.post("/preview")
def order_preview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return preview_order(db, current_user.id)


@router.post("/place")
def order_place(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return place_order(
        db=db,
        user_id=current_user.id,
        confirmation_id=payload.confirmation_id,
        high_value_challenge_id=payload.high_value_challenge_id,
    )


@router.get("")
def orders_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_orders(db, current_user.id)


@router.get("/{order_id}")
def order_detail(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_order(db, current_user.id, order_id)


@router.get("/{order_id}/track")
def order_track(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_order(db, current_user.id, order_id)


@router.get("/{order_id}/stream")
async def order_stream(
    order_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    # Use a short-lived session and release all DB locks before streaming
    init_db = SessionLocal()
    try:
        initial = get_order(init_db, current_user.id, order_id)
    finally:
        init_db.close()

    async def event_generator():
        event_id = 1
        last_status = initial["status"]
        yield f"id: {event_id}\nevent: order_status\ndata: {json.dumps(initial)}\n\n"
        event_id += 1

        if last_status in TERMINAL_STATES:
            return

        for _ in range(120):
            if await request.is_disconnected():
                break
            await asyncio.sleep(2.0)
            poll_db = SessionLocal()
            try:
                snap = get_order(poll_db, current_user.id, order_id)
            finally:
                poll_db.close()

            if snap["status"] != last_status:
                last_status = snap["status"]
                yield f"id: {event_id}\nevent: order_status\ndata: {json.dumps(snap)}\n\n"
                event_id += 1
                if last_status in TERMINAL_STATES:
                    break
            else:
                yield f": heartbeat\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{order_id}/cancel")
def order_cancel(
    order_id: str,
    payload: CancelOrderRequest = CancelOrderRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cancel_order(db, current_user.id, order_id, reason=payload.reason)
