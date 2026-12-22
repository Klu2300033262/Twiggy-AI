"""Reusable catalogue discovery, safe filtering, and menu service.

Designed to be shared by both FastAPI REST routers and future MCP tools.
All dietary, allergen, budget, availability, and combined same-dish rules
are enforced here in backend code.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.domain import (
    DIET_COMPATIBILITY_MATRIX,
    normalize_allergens,
    normalize_city,
    normalize_diet,
)
from app.models import Dish, Restaurant, UserAddress, UserProfile
from app.services.eta import compute_eta

DIET_STRICTNESS = {
    "nonveg": 0,
    "eggetarian": 1,
    "veg": 2,
    "jain": 3,
}


def rupees_to_paise(amount: Decimal | int | float) -> int:
    return int((Decimal(str(amount)) * 100).quantize(Decimal("1")))


def paise_to_rupees(paise: int) -> float:
    return float(Decimal(paise) / Decimal(100))


def effective_diet(stored_diet: str, requested_diet: str | None) -> tuple[str, bool]:
    """Return (effective_diet, conflict_detected).

    A request may narrow the user's stored diet (e.g. nonveg -> veg),
    but may NEVER weaken it (e.g. veg -> nonveg).
    """
    stored = normalize_diet(stored_diet)
    if requested_diet is None:
        return stored, False
    req = normalize_diet(requested_diet)
    if DIET_STRICTNESS[req] < DIET_STRICTNESS[stored]:
        return stored, True
    return req, False


def is_dish_diet_compatible(dish: Dish, diet: str, require_jain: bool = False) -> bool:
    rules = DIET_COMPATIBILITY_MATRIX[diet]
    if not rules.get(dish.veg_type, False):
        return False
    if (rules.get("requires_jain_friendly", False) or require_jain) and not dish.jain_friendly:
        return False
    return True


def dish_exclusion_reasons(
    dish: Dish,
    restaurant: Restaurant,
    diet: str,
    require_jain: bool,
    excluded_allergens: set[str],
    min_price_paise: int | None,
    max_price_paise: int | None,
    min_rating: float | None,
    min_spice: int | None,
    max_spice: int | None,
    max_eta: int | None,
    eta_minutes: int,
) -> list[str]:
    reasons: list[str] = []
    if not restaurant.is_open:
        reasons.append("restaurant_closed")
    if not is_dish_diet_compatible(dish, diet, require_jain=require_jain):
        if (diet == "jain" or require_jain) and not dish.jain_friendly:
            reasons.append("not_jain_friendly")
        else:
            reasons.append(f"diet_incompatible:{dish.veg_type}")
    if excluded_allergens:
        if dish.allergens is None:
            reasons.append("allergen_metadata_unknown")
        else:
            dish_allergens, _ = normalize_allergens(list(dish.allergens))
            overlap = sorted(excluded_allergens.intersection(dish_allergens))
            for a in overlap:
                reasons.append(f"contains_allergen:{a}")
    if min_price_paise is not None and dish.price_paise < min_price_paise:
        reasons.append("price_below_min")
    if max_price_paise is not None and dish.price_paise > max_price_paise:
        reasons.append("price_above_max")
    if min_rating is not None and dish.rating < min_rating:
        reasons.append("dish_rating_below_min")
    if min_spice is not None and dish.spice_level < min_spice:
        reasons.append("spice_below_min")
    if max_spice is not None and dish.spice_level > max_spice:
        reasons.append("spice_above_max")
    if max_eta is not None and eta_minutes > max_eta:
        reasons.append("eta_above_max")
    return reasons


def resolve_user_location(
    db: Session,
    user_id: str,
    city: str,
) -> tuple[float | None, float | None, bool]:
    """Use default address coordinates if available, else deterministic city centroid."""
    addr = db.scalar(
        select(UserAddress).where(
            UserAddress.user_id == user_id,
            UserAddress.is_default.is_(True),
        )
    )
    if addr is not None and addr.lat is not None and addr.lng is not None:
        return addr.lat, addr.lng, False

    row = db.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(Restaurant.city == city)
    ).one_or_none()
    if row is not None and row[0] is not None and row[1] is not None:
        return float(row[0]), float(row[1]), True
    return None, None, True


@dataclass(frozen=True)
class SearchParams:
    q: str | None = None
    restaurant_name: str | None = None
    dish_name: str | None = None
    city: str | None = None
    cuisine: str | None = None
    diet: str | None = None
    jain_only: bool = False
    exclude_allergens: list[str] | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    max_budget: Decimal | None = None
    min_restaurant_rating: float | None = None
    min_dish_rating: float | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    max_eta: int | None = None
    include_closed: bool = False
    sort: str = "relevance"
    page: int = 1
    page_size: int = 20


def search_catalogue(
    db: Session,
    profile: UserProfile,
    user_id: str,
    params: SearchParams,
) -> dict[str, Any]:
    target_city = normalize_city(params.city) if params.city else profile.city
    eff_diet, diet_conflict = effective_diet(profile.diet, params.diet)

    stored_allergens, _ = normalize_allergens(list(profile.allergens or []))
    req_allergens, _ = normalize_allergens(list(params.exclude_allergens or []))
    excluded_allergens = set(stored_allergens).union(req_allergens)

    # Budget / price enforcement (cannot silently exceed stored default budget)
    budget_paise_candidates: list[int] = []
    if profile.default_budget_paise is not None:
        budget_paise_candidates.append(profile.default_budget_paise)
    if params.max_budget is not None:
        budget_paise_candidates.append(rupees_to_paise(params.max_budget))
    if params.max_price is not None:
        budget_paise_candidates.append(rupees_to_paise(params.max_price))
    effective_max_price_paise = min(budget_paise_candidates) if budget_paise_candidates else None
    min_price_paise = rupees_to_paise(params.min_price) if params.min_price is not None else None

    user_lat, user_lng, used_fallback = resolve_user_location(db, user_id, target_city)

    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.city == target_city)
    )
    if not params.include_closed:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if params.cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{params.cuisine.strip()}%"))
    if params.restaurant_name:
        stmt = stmt.where(Restaurant.name.ilike(f"%{params.restaurant_name.strip()}%"))
    if params.min_restaurant_rating is not None:
        stmt = stmt.where(Restaurant.rating >= params.min_restaurant_rating)

    restaurants = db.scalars(stmt).all()

    q_lower = params.q.strip().lower() if params.q else None
    dish_name_lower = params.dish_name.strip().lower() if params.dish_name else None

    matched_restaurants: list[dict[str, Any]] = []
    total_matching_dishes = 0

    for rest in restaurants:
        eligible_dishes: list[dict[str, Any]] = []
        for dish in rest.dishes:
            if dish_name_lower and dish_name_lower not in dish.name.lower():
                continue
            if q_lower and (
                q_lower not in dish.name.lower()
                and q_lower not in rest.name.lower()
                and q_lower not in rest.cuisine.lower()
            ):
                continue

            eta = compute_eta(
                prep_minutes=dish.prep_minutes,
                restaurant_lat=rest.lat,
                restaurant_lng=rest.lng,
                user_lat=user_lat,
                user_lng=user_lng,
                used_fallback_location=used_fallback,
            )

            reasons = dish_exclusion_reasons(
                dish=dish,
                restaurant=rest,
                diet=eff_diet,
                require_jain=params.jain_only,
                excluded_allergens=excluded_allergens,
                min_price_paise=min_price_paise,
                max_price_paise=effective_max_price_paise,
                min_rating=params.min_dish_rating,
                min_spice=params.min_spice,
                max_spice=params.max_spice,
                max_eta=params.max_eta,
                eta_minutes=eta.delivery_eta_minutes,
            )
            # When include_closed=True, still allow viewing closed restaurants' dishes
            # (other safety constraints still apply).
            blocking = [r for r in reasons if not (params.include_closed and r == "restaurant_closed")]
            if blocking:
                continue

            eligible_dishes.append(
                {
                    "id": dish.id,
                    "restaurant_id": dish.restaurant_id,
                    "name": dish.name,
                    "veg_type": dish.veg_type,
                    "jain_friendly": dish.jain_friendly,
                    "declared_allergens": list(dish.allergens or []),
                    "spice_level": dish.spice_level,
                    "price_inr": paise_to_rupees(dish.price_paise),
                    "price_paise": dish.price_paise,
                    "rating": dish.rating,
                    "prep_minutes": eta.prep_minutes,
                    "estimated_distance_km": eta.estimated_distance_km,
                    "estimated_travel_minutes": eta.estimated_travel_minutes,
                    "delivery_eta_minutes": eta.delivery_eta_minutes,
                    "eta_method": eta.method,
                    "used_fallback_location": eta.used_fallback_location,
                    "orderable": bool(rest.is_open),
                }
            )

        if not eligible_dishes:
            continue

        # Sort dishes deterministically inside each restaurant
        if params.sort == "price_asc":
            eligible_dishes.sort(key=lambda d: (d["price_paise"], d["id"]))
        elif params.sort == "price_desc":
            eligible_dishes.sort(key=lambda d: (-d["price_paise"], d["id"]))
        elif params.sort == "rating_desc":
            eligible_dishes.sort(key=lambda d: (-d["rating"], d["id"]))
        elif params.sort == "eta_asc":
            eligible_dishes.sort(key=lambda d: (d["delivery_eta_minutes"], d["id"]))
        else:
            eligible_dishes.sort(key=lambda d: (-d["rating"], d["price_paise"], d["id"]))

        total_matching_dishes += len(eligible_dishes)
        matched_restaurants.append(
            {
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
                "matching_dish_count": len(eligible_dishes),
                "dishes": eligible_dishes,
            }
        )

    # Sort restaurants deterministically
    if params.sort == "price_asc":
        matched_restaurants.sort(key=lambda r: (min(d["price_paise"] for d in r["dishes"]), r["id"]))
    elif params.sort == "price_desc":
        matched_restaurants.sort(key=lambda r: (-max(d["price_paise"] for d in r["dishes"]), r["id"]))
    elif params.sort == "rating_desc":
        matched_restaurants.sort(key=lambda r: (-r["rating"], r["id"]))
    elif params.sort == "eta_asc":
        matched_restaurants.sort(key=lambda r: (min(d["delivery_eta_minutes"] for d in r["dishes"]), r["id"]))
    else:
        matched_restaurants.sort(key=lambda r: (-r["matching_dish_count"], -r["rating"], r["id"]))

    total_restaurants = len(matched_restaurants)
    start = (params.page - 1) * params.page_size
    paged_restaurants = matched_restaurants[start : start + params.page_size]

    message = None
    if total_restaurants == 0:
        if diet_conflict:
            message = (
                f"No matching dishes found. Your stored dietary restriction ({profile.diet}) "
                f"cannot be weakened by requested diet={params.diet!r}."
            )
        else:
            message = "No dishes matched all active safety, dietary, allergen, price, and ETA constraints."

    return {
        "metadata": {
            "total_matching_restaurants": total_restaurants,
            "total_matching_dishes": total_matching_dishes,
            "page": params.page,
            "page_size": params.page_size,
            "applied_city": target_city,
            "effective_diet": eff_diet,
            "diet_conflict_detected": diet_conflict,
            "effective_excluded_allergens": sorted(excluded_allergens),
            "applied_max_price_paise": effective_max_price_paise,
            "applied_max_price_inr": (
                paise_to_rupees(effective_max_price_paise)
                if effective_max_price_paise is not None
                else None
            ),
            "used_fallback_location": used_fallback,
            "allergen_notice": (
                "Allergen filtering uses the supplied catalogue's declared allergen metadata "
                "and does not guarantee absence of real-world cross-contamination."
            ),
            "eta_notice": "ETA is a deterministic simulated estimate, not live traffic.",
            "message": message,
        },
        "restaurants": paged_restaurants,
    }


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    profile: UserProfile,
    user_id: str,
    include_ineligible: bool = False,
) -> dict[str, Any] | None:
    rest = db.scalar(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id)
    )
    if rest is None:
        return None

    user_lat, user_lng, used_fallback = resolve_user_location(db, user_id, rest.city)
    excluded_allergens = set(normalize_allergens(list(profile.allergens or []))[0])

    eligible: list[dict[str, Any]] = []
    ineligible: list[dict[str, Any]] = []

    for dish in sorted(rest.dishes, key=lambda d: d.id):
        eta = compute_eta(
            prep_minutes=dish.prep_minutes,
            restaurant_lat=rest.lat,
            restaurant_lng=rest.lng,
            user_lat=user_lat,
            user_lng=user_lng,
            used_fallback_location=used_fallback,
        )
        reasons = dish_exclusion_reasons(
            dish=dish,
            restaurant=rest,
            diet=profile.diet,
            require_jain=False,
            excluded_allergens=excluded_allergens,
            min_price_paise=None,
            max_price_paise=profile.default_budget_paise,
            min_rating=None,
            min_spice=None,
            max_spice=None,
            max_eta=None,
            eta_minutes=eta.delivery_eta_minutes,
        )
        item = {
            "id": dish.id,
            "restaurant_id": dish.restaurant_id,
            "name": dish.name,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "declared_allergens": list(dish.allergens or []),
            "spice_level": dish.spice_level,
            "price_inr": paise_to_rupees(dish.price_paise),
            "price_paise": dish.price_paise,
            "rating": dish.rating,
            "prep_minutes": eta.prep_minutes,
            "estimated_distance_km": eta.estimated_distance_km,
            "estimated_travel_minutes": eta.estimated_travel_minutes,
            "delivery_eta_minutes": eta.delivery_eta_minutes,
            "eta_method": eta.method,
            "used_fallback_location": eta.used_fallback_location,
            "orderable": bool(rest.is_open) and len(reasons) == 0,
            "exclusion_reasons": reasons,
        }
        if not reasons:
            eligible.append(item)
        else:
            ineligible.append(item)

    return {
        "restaurant": {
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
        },
        "eligible_dishes": eligible,
        "ineligible_dishes": ineligible if include_ineligible else [],
        "ineligible_count": len(ineligible),
    }
