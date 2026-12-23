"""Small, dependency-free geo helpers (straight-line distance, no external API)."""
import math

EARTH_RADIUS_KM = 6371.0088
DEFAULT_RADIUS_KM = 10


def parse_point(lat, lng):
    """Return (lat, lng) as floats if they are a valid coordinate pair, else None."""
    try:
        la, lo = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    if not (-90 <= la <= 90 and -180 <= lo <= 180):
        return None
    if la == 0 and lo == 0:          # "null island" = unset/garbage
        return None
    return la, lo


def haversine_km(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def vendor_distance_km(vendor, point):
    """Straight-line km from vendor to point (lat, lng), or None if either is unknown."""
    vp = parse_point(vendor.user_profile.latitude, vendor.user_profile.longitude)
    if not vp or not point:
        return None
    return haversine_km(vp[0], vp[1], point[0], point[1])


def delivery_check(vendor, point):
    """(ok, distance_km, radius_km). ok is True when the location is unknown."""
    radius = getattr(vendor, 'delivery_radius_km', None) or DEFAULT_RADIUS_KM
    dist = vendor_distance_km(vendor, point)
    if dist is None:
        return True, None, radius
    return dist <= radius, dist, radius
