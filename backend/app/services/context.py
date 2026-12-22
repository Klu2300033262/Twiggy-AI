"""Time-aware (Asia/Kolkata) and optional weather-aware recommendation context.

Context is strictly advisory (soft ranking preference). It never overrides
dietary, allergen, budget, ETA, restaurant availability, or confirmation rules.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx

IST = ZoneInfo("Asia/Kolkata")

# Approximate city centroids for supported dataset cities (advisory weather only)
_CITY_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "chennai": (13.0827, 80.2707),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "kolkata": (22.5726, 88.3639),
    "mumbai": (19.0760, 72.8777),
}

# Short in-memory cache: city_lower -> (expires_at_utc, weather_dict | None)
_WEATHER_CACHE: dict[str, tuple[datetime, dict[str, Any] | None]] = {}
_CACHE_TTL = timedelta(minutes=15)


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


def _weather_label(code: int | None) -> str:
    if code is None:
        return "unknown"
    if code == 0:
        return "clear"
    if code in (1, 2, 3):
        return "partly_cloudy"
    if code in (45, 48):
        return "foggy"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "rainy"
    if code in (95, 96, 99):
        return "thunderstorm"
    return "mild"


async def fetch_city_weather(city: str | None) -> dict[str, Any] | None:
    """Fetch optional current weather from Open-Meteo with caching & safe fallback."""
    if not city:
        return None
    key = city.strip().lower()
    coords = _CITY_COORDS.get(key)
    if not coords:
        return None

    now_utc = datetime.now(timezone.utc)
    cached = _WEATHER_CACHE.get(key)
    if cached and cached[0] > now_utc:
        return cached[1]

    lat, lon = coords
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&current=temperature_2m,precipitation,weather_code"
    )
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                _WEATHER_CACHE[key] = (now_utc + timedelta(minutes=2), None)
                return None
            data = resp.json()
            cur = data.get("current") or {}
            wcode = cur.get("weather_code")
            weather = {
                "source": "open-meteo",
                "temperature_c": cur.get("temperature_2m"),
                "precipitation_mm": cur.get("precipitation"),
                "weather_code": wcode,
                "condition": _weather_label(wcode),
            }
            _WEATHER_CACHE[key] = (now_utc + _CACHE_TTL, weather)
            return weather
    except Exception:
        _WEATHER_CACHE[key] = (now_utc + timedelta(minutes=2), None)
        return None


def build_soft_context(
    city: str,
    language: str = "en-IN",
    now: datetime | None = None,
    weather: dict[str, Any] | None = None,
) -> dict:
    dt = (now or datetime.now(IST)).astimezone(IST)
    return {
        "city": city,
        "timezone": "Asia/Kolkata",
        "local_time": dt.isoformat(),
        "meal_period": get_meal_period(dt),
        "response_language": language,
        "weather": weather,
    }
