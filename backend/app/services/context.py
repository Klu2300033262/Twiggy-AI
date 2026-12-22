"""Time-aware (Asia/Kolkata) and optional weather-aware recommendation context.

Context is strictly advisory (soft ranking preference). It never overrides
dietary, allergen, budget, ETA, restaurant availability, or confirmation rules.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def get_meal_period(now: datetime | None = None) -> str:
    dt = (now or datetime.now(IST)).astimezone(IST)
    hour = dt.hour
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "evening_snacks"
    if 19 <= hour < 23:
        return "dinner"
    return "late_night"


def build_soft_context(city: str, language: str = "en-IN", now: datetime | None = None) -> dict:
    dt = (now or datetime.now(IST)).astimezone(IST)
    return {
        "city": city,
        "timezone": "Asia/Kolkata",
        "local_time": dt.isoformat(),
        "meal_period": get_meal_period(dt),
        "response_language": language,
        "weather": None,  # Optional live weather unavailable when offline/not configured
    }
