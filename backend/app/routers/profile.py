from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.domain import normalize_allergens
from app.models import User, UserAddress, UserProfile
from app.schemas import ProfileResponse, ProfileUpdateRequest
from app.security import get_current_user

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _rupees_to_paise(amount: Decimal) -> int:
    return int((amount * 100).quantize(Decimal("1")))


def _build_profile_response(user: User, profile: UserProfile, db: Session) -> ProfileResponse:
    default_addr = db.scalar(
        select(UserAddress.id).where(
            UserAddress.user_id == user.id,
            UserAddress.is_default.is_(True),
        )
    )
    budget_rupees = (
        (Decimal(profile.default_budget_paise) / Decimal(100))
        if profile.default_budget_paise is not None
        else None
    )
    return ProfileResponse(
        user_id=user.id,
        name=user.name,
        email=user.email,
        city=profile.city,
        diet=profile.diet,
        allergens=list(profile.allergens or []),
        allergens_raw=list(profile.allergens_raw or []),
        default_budget=budget_rupees,
        default_budget_paise=profile.default_budget_paise,
        default_address_id=default_addr,
    )


def _get_or_create_profile(user: User, db: Session) -> UserProfile:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if profile is None:
        profile = UserProfile(
            user_id=user.id,
            city="Bengaluru",
            diet="veg",
            allergens=[],
            allergens_raw=[],
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("", response_model=ProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(current_user, db)
    return _build_profile_response(current_user, profile, db)


@router.patch("", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(current_user, db)

    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.city is not None:
        profile.city = payload.city
    if payload.diet is not None:
        profile.diet = payload.diet
    if payload.allergens is not None:
        normalized, originals = normalize_allergens(payload.allergens)
        profile.allergens = normalized
        profile.allergens_raw = originals
    if payload.default_budget is not None:
        profile.default_budget_paise = _rupees_to_paise(payload.default_budget)

    db.commit()
    db.refresh(current_user)
    db.refresh(profile)
    return _build_profile_response(current_user, profile, db)
