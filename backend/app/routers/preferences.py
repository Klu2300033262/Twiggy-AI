"""Per-user preference memory API ("Genie remembers")."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserPreferenceMemory, UserProfile
from app.security import ensure_owner, get_current_user

router = APIRouter(prefix="/api/preferences", tags=["preferences"])


class MemorySettingsRequest(BaseModel):
    memory_enabled: bool


def _get_or_create_profile(db: Session, user_id: str) -> UserProfile:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    if profile is None:
        profile = UserProfile(
            user_id=user_id,
            city="Bengaluru",
            diet="veg",
            allergens=[],
            allergens_raw=[],
            memory_enabled=True,
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("")
def list_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(db, current_user.id)
    rows = db.scalars(
        select(UserPreferenceMemory)
        .where(UserPreferenceMemory.user_id == current_user.id)
        .order_by(UserPreferenceMemory.frequency.desc(), UserPreferenceMemory.updated_at.desc())
    ).all()
    return {
        "memory_enabled": bool(profile.memory_enabled),
        "preferences": [
            {
                "id": r.id,
                "pref_type": r.pref_type,
                "pref_value": r.pref_value,
                "source": r.source,
                "frequency": r.frequency,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.patch("/settings")
def update_memory_settings(
    payload: MemorySettingsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(db, current_user.id)
    profile.memory_enabled = payload.memory_enabled
    db.commit()
    return {"memory_enabled": bool(profile.memory_enabled)}


@router.delete("/{pref_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_preference(
    pref_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(UserPreferenceMemory, pref_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preference not found")
    ensure_owner(row.user_id, current_user)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def clear_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.execute(delete(UserPreferenceMemory).where(UserPreferenceMemory.user_id == current_user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
