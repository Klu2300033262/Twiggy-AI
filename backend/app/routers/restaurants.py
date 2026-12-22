from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Restaurant, User, UserProfile
from app.security import get_current_user
from app.services.catalogue import SearchParams, get_restaurant_menu, search_catalogue

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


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


@router.get("/search")
def search_restaurants(
    q: str | None = Query(default=None, max_length=120),
    restaurant_name: str | None = Query(default=None, max_length=120),
    dish_name: str | None = Query(default=None, max_length=120),
    city: str | None = Query(default=None, max_length=64),
    cuisine: str | None = Query(default=None, max_length=64),
    diet: str | None = Query(default=None, max_length=20),
    jain_only: bool = Query(default=False),
    exclude_allergens: list[str] = Query(default_factory=list),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, gt=0),
    max_budget: Decimal | None = Query(default=None, gt=0),
    min_restaurant_rating: float | None = Query(default=None, ge=0, le=5),
    min_dish_rating: float | None = Query(default=None, ge=0, le=5),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_eta: int | None = Query(default=None, gt=0),
    include_closed: bool = Query(default=False),
    sort: Literal["relevance", "price_asc", "price_desc", "rating_desc", "eta_asc"] = Query(
        default="relevance"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="min_price cannot be greater than max_price",
        )
    if min_spice is not None and max_spice is not None and min_spice > max_spice:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="min_spice cannot be greater than max_spice",
        )

    profile = _get_or_create_profile(current_user, db)
    params = SearchParams(
        q=q,
        restaurant_name=restaurant_name,
        dish_name=dish_name,
        city=city,
        cuisine=cuisine,
        diet=diet,
        jain_only=jain_only,
        exclude_allergens=exclude_allergens,
        min_price=min_price,
        max_price=max_price,
        max_budget=max_budget,
        min_restaurant_rating=min_restaurant_rating,
        min_dish_rating=min_dish_rating,
        min_spice=min_spice,
        max_spice=max_spice,
        max_eta=max_eta,
        include_closed=include_closed,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    try:
        return search_catalogue(db, profile, current_user.id, params)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/{restaurant_id}")
def get_restaurant(
    restaurant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rest = db.get(Restaurant, restaurant_id)
    if rest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")
    return {
        "id": rest.id,
        "name": rest.name,
        "cuisine": rest.cuisine,
        "city": rest.city,
        "lat": rest.lat,
        "lng": rest.lng,
        "rating": rest.rating,
        "open_hours": rest.open_hours,
        "is_open": rest.is_open,
        "price_band": rest.price_band,
        "orderable": bool(rest.is_open),
    }


@router.get("/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    include_ineligible: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(current_user, db)
    result = get_restaurant_menu(
        db=db,
        restaurant_id=restaurant_id,
        profile=profile,
        user_id=current_user.id,
        include_ineligible=include_ineligible,
    )
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")
    return result
