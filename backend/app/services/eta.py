from math import asin, ceil, cos, radians, sin, sqrt

from app.config import settings
from app.models import Restaurant, User

EARTH_RADIUS_KM = 6371


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line distance over the Earth's surface (haversine formula)."""
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(h))


def travel_minutes(user: User, restaurant: Restaurant) -> int | None:
    """None when the restaurant is in another city, because it cannot deliver."""
    if restaurant.city != user.city:
        return None
    km = distance_km(user.lat, user.lng, restaurant.lat, restaurant.lng) * settings.road_factor
    return ceil(km / settings.travel_speed_kmh * 60)


def eta_minutes(prep_minutes: list[int], travel: int | None) -> int | None:
    """Dishes cook in parallel, so only the slowest one counts."""
    if travel is None or not prep_minutes:
        return None
    return max(prep_minutes) + travel
