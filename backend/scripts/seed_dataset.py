"""Idempotent dataset seeding script for Twiggy Genie.

Loads restaurants and dishes from the official extracted JSON dataset.
Preserves exact IDs, descriptions (as untrusted data), spice_level 0..5,
allergens, dietary classifications, availability, coordinates, and prep times.
Converts rupee prices to integer paise (price * 100) using Decimal.
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import Dish, Restaurant  # noqa: E402

DATASET_DIR = ROOT / "data" / "raw" / "extracted" / "twiggy_genie_v1"


def rupees_to_paise(amount: int | float | str) -> int:
    return int((Decimal(str(amount)) * 100).to_integral_exact())


def seed_database() -> dict[str, int]:
    with (DATASET_DIR / "restaurants.json").open("r", encoding="utf-8") as f:
        restaurants_data = json.load(f)
    with (DATASET_DIR / "dishes.json").open("r", encoding="utf-8") as f:
        dishes_data = json.load(f)

    db = SessionLocal()
    try:
        r_rows = [
            {
                "id": r["id"],
                "name": r["name"],
                "city": r["city"],
                "cuisine": r["cuisine"],
                "description": r["description"],
                "lat": r["lat"],
                "lng": r["lng"],
                "rating": r["rating"],
                "open_hours": r["open_hours"],
                "is_open": bool(r["is_open"]),
                "price_band": int(r["price_band"]),
            }
            for r in restaurants_data
        ]
        r_stmt = pg_insert(Restaurant).values(r_rows)
        r_stmt = r_stmt.on_conflict_do_update(
            index_elements=[Restaurant.id],
            set_={
                "name": r_stmt.excluded.name,
                "city": r_stmt.excluded.city,
                "cuisine": r_stmt.excluded.cuisine,
                "description": r_stmt.excluded.description,
                "lat": r_stmt.excluded.lat,
                "lng": r_stmt.excluded.lng,
                "rating": r_stmt.excluded.rating,
                "open_hours": r_stmt.excluded.open_hours,
                "is_open": r_stmt.excluded.is_open,
                "price_band": r_stmt.excluded.price_band,
            },
        )
        db.execute(r_stmt)

        d_rows = [
            {
                "id": d["id"],
                "restaurant_id": d["restaurant_id"],
                "name": d["name"],
                "veg_type": d["veg_type"],
                "jain_friendly": bool(d["jain_friendly"]),
                "spice_level": int(d["spice_level"]),
                "allergens": list(d.get("allergens") or []),
                "price_paise": rupees_to_paise(d["price"]),
                "prep_minutes": int(d["prep_minutes"]),
                "rating": d["rating"],
            }
            for d in dishes_data
        ]
        d_stmt = pg_insert(Dish).values(d_rows)
        d_stmt = d_stmt.on_conflict_do_update(
            index_elements=[Dish.id],
            set_={
                "restaurant_id": d_stmt.excluded.restaurant_id,
                "name": d_stmt.excluded.name,
                "veg_type": d_stmt.excluded.veg_type,
                "jain_friendly": d_stmt.excluded.jain_friendly,
                "spice_level": d_stmt.excluded.spice_level,
                "allergens": d_stmt.excluded.allergens,
                "price_paise": d_stmt.excluded.price_paise,
                "prep_minutes": d_stmt.excluded.prep_minutes,
                "rating": d_stmt.excluded.rating,
            },
        )
        db.execute(d_stmt)
        db.commit()

        return {
            "restaurants": db.query(Restaurant).count(),
            "dishes": db.query(Dish).count(),
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    counts = seed_database()
    print(json.dumps(counts, indent=2))
