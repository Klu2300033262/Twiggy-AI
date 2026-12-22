"""Centralized deterministic safety guardrail engine for Twiggy Genie.

Reusable across:
- REST cart endpoints
- Future MCP tools
- Future order preview / placement
- Future Genie AI agent

All safety rules are enforced in code using authoritative PostgreSQL state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException, status

from app.domain import DIET_COMPATIBILITY_MATRIX, normalize_allergens
from app.models import Dish, Restaurant, UserProfile

MAX_ITEM_QUANTITY = 20
MAX_CART_TOTAL_QUANTITY = 50


class GuardrailError(HTTPException):
    def __init__(
        self,
        code: str,
        message: str,
        http_status: int = status.HTTP_400_BAD_REQUEST,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            status_code=http_status,
            detail={
                "error": {
                    "code": code,
                    "message": message,
                    "details": details or {},
                }
            },
        )
        self.code = code
        self.error_details = details or {}


@dataclass
class ValidationResult:
    ok: bool
    code: str | None = None
    message: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


def validate_quantity(quantity: int, max_qty: int = MAX_ITEM_QUANTITY) -> ValidationResult:
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
        return ValidationResult(
            ok=False,
            code="INVALID_QUANTITY",
            message="Quantity must be a positive integer.",
            details={"quantity": quantity},
        )
    if quantity > max_qty:
        return ValidationResult(
            ok=False,
            code="INVALID_QUANTITY",
            message=f"Quantity cannot exceed {max_qty} per item.",
            details={"quantity": quantity, "max_quantity": max_qty},
        )
    return ValidationResult(ok=True)


def validate_dish_for_user(
    dish: Dish,
    restaurant: Restaurant,
    profile: UserProfile,
    extra_excluded_allergens: list[str] | None = None,
    require_city_match: bool = True,
) -> list[ValidationResult]:
    """Return a list of failed ValidationResults (empty if fully eligible)."""
    failures: list[ValidationResult] = []

    if not restaurant.is_open:
        failures.append(
            ValidationResult(
                ok=False,
                code="RESTAURANT_CLOSED",
                message=f"Restaurant {restaurant.name} is currently closed.",
                details={"restaurant_id": restaurant.id, "is_open": False},
            )
        )

    if require_city_match and restaurant.city.lower() != profile.city.lower():
        failures.append(
            ValidationResult(
                ok=False,
                code="CITY_MISMATCH",
                message=(
                    f"Restaurant is in {restaurant.city}, which does not match "
                    f"your delivery city ({profile.city})."
                ),
                details={"restaurant_city": restaurant.city, "user_city": profile.city},
            )
        )

    diet_rules = DIET_COMPATIBILITY_MATRIX[profile.diet]
    if not diet_rules.get(dish.veg_type, False):
        failures.append(
            ValidationResult(
                ok=False,
                code="DIET_VIOLATION",
                message=(
                    f"Dish {dish.name!r} ({dish.veg_type}) violates your "
                    f"{profile.diet} dietary preference."
                ),
                details={"dish_veg_type": dish.veg_type, "profile_diet": profile.diet},
            )
        )
    elif diet_rules.get("requires_jain_friendly", False) and not dish.jain_friendly:
        failures.append(
            ValidationResult(
                ok=False,
                code="DIET_VIOLATION",
                message=f"Dish {dish.name!r} is not marked Jain-friendly.",
                details={"jain_friendly": False, "profile_diet": profile.diet},
            )
        )

    stored_allergens, _ = normalize_allergens(list(profile.allergens or []))
    req_allergens, _ = normalize_allergens(list(extra_excluded_allergens or []))
    excluded = set(stored_allergens).union(req_allergens)

    if excluded:
        if dish.allergens is None:
            failures.append(
                ValidationResult(
                    ok=False,
                    code="ALLERGEN_DATA_UNKNOWN",
                    message=(
                        f"Allergen metadata for {dish.name!r} is missing and cannot "
                        "be verified against your allergy restrictions."
                    ),
                    details={"dish_id": dish.id},
                )
            )
        else:
            dish_allergens, _ = normalize_allergens(list(dish.allergens))
            overlap = sorted(excluded.intersection(dish_allergens))
            if overlap:
                failures.append(
                    ValidationResult(
                        ok=False,
                        code="ALLERGEN_VIOLATION",
                        message=(
                            f"Dish {dish.name!r} declares excluded allergen(s): "
                            f"{', '.join(overlap)}."
                        ),
                        details={
                            "dish_id": dish.id,
                            "conflicting_allergens": overlap,
                            "allergen_notice": (
                                "Based on supplied catalogue declared allergen metadata."
                            ),
                        },
                    )
                )

    return failures


def validate_budget(
    proposed_total_paise: int,
    current_total_paise: int,
    budget_paise: int | None,
) -> ValidationResult:
    if budget_paise is not None and proposed_total_paise > budget_paise:
        return ValidationResult(
            ok=False,
            code="BUDGET_EXCEEDED",
            message="This change exceeds your active budget.",
            details={
                "budget_paise": budget_paise,
                "current_total_paise": current_total_paise,
                "proposed_total_paise": proposed_total_paise,
            },
        )
    return ValidationResult(ok=True)
