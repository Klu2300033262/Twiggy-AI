"""Domain constants and normalization helpers for Twiggy Genie.

Preserves dataset semantics:
- Valid cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune
- Profile diet enum: veg, jain, eggetarian, nonveg
- Dataset veg_type: veg, egg, nonveg (maps egg -> eggetarian)
- Jain compatibility uses dish.jain_friendly metadata
- Spice levels: 0 through 5 (dataset includes 430 dishes with spice_level=0)
"""

from __future__ import annotations

VALID_CITIES: tuple[str, ...] = (
    "Bengaluru",
    "Mumbai",
    "Delhi",
    "Hyderabad",
    "Chennai",
    "Pune",
)

CITY_CANONICAL_MAP: dict[str, str] = {c.lower(): c for c in VALID_CITIES}

VALID_DIETS: tuple[str, ...] = ("veg", "jain", "eggetarian", "nonveg")

DIET_COMPATIBILITY_MATRIX: dict[str, dict[str, bool]] = {
    "veg": {"veg": True, "egg": False, "nonveg": False, "requires_jain_friendly": False},
    "jain": {"veg": True, "egg": False, "nonveg": False, "requires_jain_friendly": True},
    "eggetarian": {"veg": True, "egg": True, "nonveg": False, "requires_jain_friendly": False},
    "nonveg": {"veg": True, "egg": True, "nonveg": True, "requires_jain_friendly": False},
}

ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
}


def normalize_city(city: str) -> str:
    key = city.strip().lower()
    if key not in CITY_CANONICAL_MAP:
        raise ValueError(f"Unsupported city {city!r}. Must be one of: {', '.join(VALID_CITIES)}")
    return CITY_CANONICAL_MAP[key]


def normalize_diet(diet: str) -> str:
    val = diet.strip().lower()
    if val not in VALID_DIETS:
        raise ValueError(f"Unsupported diet {diet!r}. Must be one of: {', '.join(VALID_DIETS)}")
    return val


def normalize_allergens(allergens: list[str]) -> tuple[list[str], list[str]]:
    """Return (normalized_unique_allergens, original_inputs).

    Unknown allergens are normalized (lowercased, stripped, spaces -> underscores)
    and preserved rather than silently discarded.
    """
    originals: list[str] = []
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in allergens:
        cleaned = raw.strip()
        if not cleaned:
            continue
        originals.append(cleaned)
        lowered = cleaned.lower()
        canonical = ALLERGEN_ALIASES.get(lowered, lowered.replace(" ", "_"))
        if canonical not in seen:
            seen.add(canonical)
            normalized.append(canonical)
    return normalized, originals
