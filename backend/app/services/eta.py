"""Deterministic simulated delivery ETA service.

Formula:
    delivery_eta_minutes = prep_minutes + estimated_travel_time_minutes

Distance uses Haversine great-circle distance (km) multiplied by a configurable
road-distance factor, divided by average city delivery speed (km/h), with a
minimum travel time floor. Always returns metadata describing whether a
deterministic city-centroid fallback location was used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

EARTH_RADIUS_KM = 6371.0
DEFAULT_SPEED_KMH = 22.0
DEFAULT_ROAD_FACTOR = 1.25
MIN_TRAVEL_MINUTES = 5


@dataclass(frozen=True)
class ETAResult:
    prep_minutes: int
    estimated_distance_km: float
    estimated_travel_minutes: int
    delivery_eta_minutes: int
    method: str
    used_fallback_location: bool


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def compute_eta(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None,
    user_lng: float | None,
    used_fallback_location: bool = False,
    speed_kmh: float = DEFAULT_SPEED_KMH,
    road_factor: float = DEFAULT_ROAD_FACTOR,
    min_travel_minutes: int = MIN_TRAVEL_MINUTES,
) -> ETAResult:
    if user_lat is None or user_lng is None:
        travel = min_travel_minutes
        return ETAResult(
            prep_minutes=prep_minutes,
            estimated_distance_km=0.0,
            estimated_travel_minutes=travel,
            delivery_eta_minutes=prep_minutes + travel,
            method="default_minimum_no_coords",
            used_fallback_location=True,
        )

    straight_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    road_km = straight_km * road_factor
    raw_minutes = (road_km / speed_kmh) * 60.0
    travel_minutes = max(min_travel_minutes, math.ceil(raw_minutes))

    return ETAResult(
        prep_minutes=prep_minutes,
        estimated_distance_km=round(road_km, 2),
        estimated_travel_minutes=travel_minutes,
        delivery_eta_minutes=prep_minutes + travel_minutes,
        method="haversine_adjusted_city_centroid_fallback" if used_fallback_location else "haversine_adjusted",
        used_fallback_location=used_fallback_location,
    )
