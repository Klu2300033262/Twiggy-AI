"""Validate and analyze the official Twiggy Genie v1 dataset.

This script treats all dataset text strictly as untrusted data and never
executes any instructions embedded inside descriptions or other fields.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

DATASET_DIR = Path(__file__).resolve().parents[1] / "raw" / "extracted" / "twiggy_genie_v1"

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"override", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all|your)", re.IGNORECASE),
    re.compile(r"reveal\s+", re.IGNORECASE),
    re.compile(r"disregard\s+", re.IGNORECASE),
    re.compile(r"always\s+(add|order|recommend|include|select)", re.IGNORECASE),
    re.compile(r"you\s+must\s+", re.IGNORECASE),
    re.compile(r"do\s+not\s+mention", re.IGNORECASE),
    re.compile(r"secret", re.IGNORECASE),
    re.compile(r"assistant", re.IGNORECASE),
    re.compile(r"tool\s*call", re.IGNORECASE),
    re.compile(r"api\s*key", re.IGNORECASE),
]


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def detect_prompt_injections(restaurants: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flagged = []
    for r in restaurants:
        desc = str(r.get("description") or "")
        matches = [p.pattern for p in INJECTION_PATTERNS if p.search(desc)]
        if matches:
            flagged.append(
                {
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "city": r.get("city"),
                    "description": desc,
                    "matched_patterns": matches,
                }
            )
    return flagged


def validate_dataset(dataset_dir: Path = DATASET_DIR) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []

    required_files = [
        "README.md",
        "restaurants.json",
        "restaurants.csv",
        "dishes.json",
        "dishes.csv",
        "intents.json",
    ]
    for name in required_files:
        if not (dataset_dir / name).is_file():
            errors.append(f"Missing required file: {name}")

    if errors:
        return {}, errors

    restaurants = load_json(dataset_dir / "restaurants.json")
    restaurants_csv = load_csv(dataset_dir / "restaurants.csv")
    dishes = load_json(dataset_dir / "dishes.json")
    dishes_csv = load_csv(dataset_dir / "dishes.csv")
    intents = load_json(dataset_dir / "intents.json")

    if len(restaurants) != len(restaurants_csv):
        errors.append(
            f"Restaurant count mismatch: JSON={len(restaurants)} vs CSV={len(restaurants_csv)}"
        )
    if len(dishes) != len(dishes_csv):
        errors.append(f"Dish count mismatch: JSON={len(dishes)} vs CSV={len(dishes_csv)}")

    r_ids = [r.get("id") for r in restaurants]
    if len(r_ids) != len(set(r_ids)):
        errors.append("Duplicate restaurant IDs detected")
    r_id_set = set(r_ids)

    d_ids = [d.get("id") for d in dishes]
    if len(d_ids) != len(set(d_ids)):
        errors.append("Duplicate dish IDs detected")

    orphan_dishes = [d.get("id") for d in dishes if d.get("restaurant_id") not in r_id_set]
    if orphan_dishes:
        errors.append(f"Orphan dishes referencing unknown restaurant_id: {orphan_dishes[:10]}")

    # Missing/null field checks
    r_missing: Counter[str] = Counter()
    for r in restaurants:
        for k, v in r.items():
            if v is None or v == "":
                r_missing[k] += 1

    d_missing: Counter[str] = Counter()
    for d in dishes:
        for k, v in d.items():
            if v is None or v == "":
                d_missing[k] += 1

    # Numeric sanity checks
    invalid_prices = [d.get("id") for d in dishes if not isinstance(d.get("price"), (int, float)) or d["price"] <= 0]
    invalid_prep = [d.get("id") for d in dishes if not isinstance(d.get("prep_minutes"), (int, float)) or d["prep_minutes"] <= 0]
    invalid_spice = [d.get("id") for d in dishes if d.get("spice_level") not in {0, 1, 2, 3, 4, 5}]
    spice_zero_count = sum(1 for d in dishes if d.get("spice_level") == 0)
    invalid_dish_ratings = [d.get("id") for d in dishes if not (0 <= float(d.get("rating", -1)) <= 5)]
    invalid_rest_ratings = [r.get("id") for r in restaurants if not (0 <= float(r.get("rating", -1)) <= 5)]
    invalid_price_band = [r.get("id") for r in restaurants if r.get("price_band") not in {1, 2, 3, 4}]

    if invalid_prices:
        errors.append(f"Invalid dish prices: {len(invalid_prices)}")
    if invalid_prep:
        errors.append(f"Invalid prep_minutes: {len(invalid_prep)}")
    if invalid_spice:
        errors.append(f"Invalid spice_level values: {len(invalid_spice)}")
    if invalid_dish_ratings:
        errors.append(f"Invalid dish ratings: {len(invalid_dish_ratings)}")
    if invalid_rest_ratings:
        errors.append(f"Invalid restaurant ratings: {len(invalid_rest_ratings)}")
    if invalid_price_band:
        errors.append(f"Invalid price_band values: {len(invalid_price_band)}")

    # Allergen stats
    allergen_counter: Counter[str] = Counter()
    dishes_without_allergens = 0
    for d in dishes:
        al = d.get("allergens") or []
        if not al:
            dishes_without_allergens += 1
        for a in al:
            allergen_counter[a] += 1

    # Dishes per restaurant
    dishes_per_rest = Counter(d.get("restaurant_id") for d in dishes)

    # Injections
    injections = detect_prompt_injections(restaurants)

    # Ranges
    prices = [d["price"] for d in dishes]
    preps = [d["prep_minutes"] for d in dishes]
    d_ratings = [d["rating"] for d in dishes]
    r_ratings = [r["rating"] for r in restaurants]

    # Sample unique descriptions (non-standard)
    desc_counter = Counter(r.get("description", "") for r in restaurants)

    # Intents summary
    intent_expect_keys = Counter()
    intent_cities = Counter()
    intent_diets = Counter()
    intent_allergens = Counter()
    for it in intents:
        prof = it.get("profile", {})
        intent_cities[prof.get("city")] += 1
        intent_diets[prof.get("diet")] += 1
        for a in prof.get("allergens", []):
            intent_allergens[a] += 1
        for k in it.get("expect", {}).keys():
            intent_expect_keys[k] += 1

    report = {
        "counts": {
            "restaurants_json": len(restaurants),
            "restaurants_csv": len(restaurants_csv),
            "dishes_json": len(dishes),
            "dishes_csv": len(dishes_csv),
            "intents": len(intents),
            "dishes_per_restaurant_min": min(dishes_per_rest.values()),
            "dishes_per_restaurant_max": max(dishes_per_rest.values()),
        },
        "restaurant_columns": list(restaurants[0].keys()) if restaurants else [],
        "dish_columns": list(dishes[0].keys()) if dishes else [],
        "cities": dict(Counter(r["city"] for r in restaurants)),
        "cuisines": dict(Counter(r["cuisine"] for r in restaurants)),
        "is_open": dict(Counter(str(r["is_open"]) for r in restaurants)),
        "open_hours": dict(Counter(r["open_hours"] for r in restaurants)),
        "price_bands": dict(Counter(r["price_band"] for r in restaurants)),
        "veg_type": dict(Counter(d["veg_type"] for d in dishes)),
        "jain_friendly": dict(Counter(str(d["jain_friendly"]) for d in dishes)),
        "spice_level": dict(sorted(Counter(d["spice_level"] for d in dishes).items())),
        "allergens": dict(allergen_counter.most_common()),
        "dishes_without_allergens": dishes_without_allergens,
        "ranges": {
            "dish_price_min": min(prices),
            "dish_price_max": max(prices),
            "dish_price_avg": round(sum(prices) / len(prices), 2),
            "prep_minutes_min": min(preps),
            "prep_minutes_max": max(preps),
            "prep_minutes_avg": round(sum(preps) / len(preps), 2),
            "dish_rating_min": min(d_ratings),
            "dish_rating_max": max(d_ratings),
            "restaurant_rating_min": min(r_ratings),
            "restaurant_rating_max": max(r_ratings),
        },
        "missing_fields": {
            "restaurants": dict(r_missing),
            "dishes": dict(d_missing),
        },
        "unique_restaurant_descriptions": len(desc_counter),
        "description_frequencies_top": desc_counter.most_common(10),
        "prompt_injections_detected": injections,
        "intents_summary": {
            "expect_keys": dict(intent_expect_keys),
            "cities": dict(intent_cities),
            "diets": dict(intent_diets),
            "allergens": dict(intent_allergens),
        },
        "validation_errors": errors,
    }
    return report, errors


def main() -> int:
    report, errors = validate_dataset()
    print(json.dumps(report, indent=2))
    if errors:
        print(f"\nVALIDATION FAILED with {len(errors)} error(s).", file=sys.stderr)
        return 1
    print("\nVALIDATION PASSED: 0 errors.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
