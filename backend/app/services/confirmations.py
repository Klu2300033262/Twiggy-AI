"""Cryptographically secure order confirmation token & high-value challenge service.

Raw confirmation IDs are generated with secrets.token_urlsafe(32) and stored ONLY
as SHA-256 hex digests in PostgreSQL. Plaintext confirmation tokens are never logged.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import settings
from app.models import OrderConfirmation


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_secure_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def is_high_value(total_paise: int) -> bool:
    return total_paise > settings.high_value_threshold_paise


def invalidate_pending_confirmations(db: Session, user_id: str) -> None:
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.state.in_(("pending", "awaiting_high_value")),
        )
        .values(state="invalidated")
    )


def create_confirmation(
    db: Session,
    user_id: str,
    cart_id: str,
    cart_version: int,
    total_paise: int,
    snapshot: dict,
) -> tuple[str, OrderConfirmation]:
    """Invalidate previous pending confirmations and issue a fresh hashed token."""
    invalidate_pending_confirmations(db, user_id)

    raw_token = generate_secure_token()
    expires_at = utcnow() + timedelta(seconds=settings.confirmation_ttl_seconds)
    conf_type = "high_value" if is_high_value(total_paise) else "standard"

    record = OrderConfirmation(
        token_hash=hash_token(raw_token),
        challenge_token_hash=None,
        order_id=None,
        user_id=user_id,
        cart_id=cart_id,
        cart_version=cart_version,
        confirmation_type=conf_type,
        state="pending",
        confirmed_total_paise=total_paise,
        snapshot=snapshot,
        expires_at=expires_at,
    )
    db.add(record)
    db.flush()
    return raw_token, record


def issue_high_value_challenge(db: Session, confirmation: OrderConfirmation) -> str:
    raw_challenge = generate_secure_token()
    confirmation.challenge_token_hash = hash_token(raw_challenge)
    confirmation.state = "awaiting_high_value"
    db.flush()
    return raw_challenge
