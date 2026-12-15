"""Server-side clients for the three free external APIs. Every call has a timeout and a Redis cache."""

import logging
import math
import re

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

TIMEOUT = (3.05, 10)  # (connect, read) seconds. Never call an outside API without a timeout.

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
PADUS_URL = (
    "https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/"
    "Manager_Name_PADUS/FeatureServer/0/query"
)

GEOCODE_TTL = 60 * 60 * 24  # 24 hours
GEOCODE_MISS_TTL = 60 * 60  # remember "not found" for an hour so junk queries don't hammer Nominatim
NOMINATIM_MIN_INTERVAL = 1  # seconds. Nominatim's usage policy: at most 1 request/second per app.
MAX_RESPONSE_BYTES = 1_000_000  # upstream payloads here are tiny; refuse anything huge
ELEVATION_TTL = 60 * 60 * 24 * 30  # terrain doesn't move: 30 days
LAND_TTL = 60 * 60 * 24  # 24 hours
LAND_PLACES = 5  # decimal places (~1 m) for land-status cache keys and queries

METERS_TO_FEET = 3.28084
LOCATION_NOT_FOUND_MESSAGE = "Couldn't locate that ZIP or place — try another"

# "35.2, -111.6" or "35.2 -111.6"
COORDINATE_PATTERN = re.compile(
    r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*(?:,|\s)\s*(-?\d{1,3}(?:\.\d+)?)\s*$"
)

# PAD-US manager codes (Mang_Name). BLM and Forest Service land is generally open to dispersed
# camping; other agencies are treated as "restricted"; private or unknown owners are "unverified".
PUBLIC_MANAGERS = {"BLM": "public_blm", "USFS": "public_usfs"}
NOT_PUBLIC_MANAGERS = {"PVT", "NGO", "UNK", "OTHR"}
OPEN_ACCESS = "OA"  # Pub_Access: Open Access. RA/XA (restricted/closed) are "restricted"; UK is unknown.
CLOSED_ACCESS = {"RA", "XA"}


class ExternalServiceError(Exception):
    """An outside API failed, timed out, or returned something unusable."""


class LocationNotFound(Exception):
    """The geocoder worked but found nothing for that text."""


def _key(prefix, lat, lon, places=4):
    # Round so near-identical points share one cache entry. Callers must query upstream with the
    # same rounded values, otherwise the first caller's exact point decides the answer for the cell.
    return f"{prefix}:{lat:.{places}f}:{lon:.{places}f}"


def _get_json(url, params, headers=None):
    """GET with a timeout and no redirects. Raises requests/ValueError on any problem."""
    response = requests.get(
        url, params=params, headers=headers, timeout=TIMEOUT, allow_redirects=False
    )
    response.raise_for_status()  # a 3xx body is never valid JSON, so it fails below as ValueError
    declared = response.headers.get("Content-Length")
    if isinstance(declared, str) and declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
        raise ValueError("response too large")
    return response.json()


def parse_coordinates(text):
    """Return (lat, lon) if the text is a valid coordinate pair, otherwise None."""
    match = COORDINATE_PATTERN.match(text or "")
    if not match:
        return None
    lat, lon = float(match.group(1)), float(match.group(2))
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


def _valid_point(lat, lon):
    return all(math.isfinite(v) for v in (lat, lon)) and -90 <= lat <= 90 and -180 <= lon <= 180


def geocode(query):
    """ZIP code or place name -> {"lat", "lon", "label"} via Nominatim (US only, cached 24h)."""
    normalized = " ".join(query.lower().split())
    key = f"geocode:{normalized}"
    cached = cache.get(key)
    if cached is not None:
        if cached.get("not_found"):
            raise LocationNotFound(normalized)
        return cached

    # App-wide limiter: all users share one outbound IP, and Nominatim bans above 1 request/second.
    if not cache.add("nominatim:slot", 1, NOMINATIM_MIN_INTERVAL):
        raise ExternalServiceError("geocoder busy")

    try:
        results = _get_json(
            NOMINATIM_URL,
            {"q": normalized, "format": "jsonv2", "limit": 1, "countrycodes": "us"},
            {"User-Agent": settings.APP_USER_AGENT},
        )
        if not isinstance(results, list):
            raise ValueError("unexpected geocoder payload")
        if results:
            top = results[0]
            lat, lon = round(float(top["lat"]), 6), round(float(top["lon"]), 6)
            if not _valid_point(lat, lon):
                raise ValueError("geocoder returned an invalid point")
            label = top.get("display_name") or normalized
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        # Log the failure type only: request exceptions embed the full URL, including user text.
        logger.warning("Nominatim lookup failed (%s)", type(exc).__name__)
        raise ExternalServiceError("geocoding unavailable") from exc

    if not results:
        cache.set(key, {"not_found": True}, GEOCODE_MISS_TTL)
        raise LocationNotFound(normalized)

    result = {"lat": lat, "lon": lon, "label": str(label)}
    cache.set(key, result, GEOCODE_TTL)
    return result


def coordinates_for(query):
    """Typed coordinates are used as-is (no network); anything else is geocoded."""
    coords = parse_coordinates(query)
    if coords:
        lat, lon = round(coords[0], 6), round(coords[1], 6)
        return lat, lon, f"{lat:.4f}, {lon:.4f}"
    found = geocode(query)
    return found["lat"], found["lon"], found["label"]


def get_elevation_ft(lat, lon):
    """Elevation in feet via Open-Meteo (cached 30 days). Returns None if it can't be fetched."""
    key = _key("elevation", lat, lon)
    cached = cache.get(key)
    if cached is not None:
        return cached

    try:
        payload = _get_json(
            OPEN_METEO_ELEVATION_URL, {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}"}
        )
        meters = payload["elevation"][0]
        if not math.isfinite(meters):
            raise ValueError("non-finite elevation")
        feet = round(meters * METERS_TO_FEET)
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("Open-Meteo elevation failed (%s)", type(exc).__name__)
        return None  # elevation is nice-to-have, so it never blocks saving a basecamp

    cache.set(key, feet, ELEVATION_TTL)
    return feet


def _classify_feature(attrs):
    manager = attrs.get("Mang_Name")
    if manager in NOT_PUBLIC_MANAGERS:
        return "unverified"
    if manager in PUBLIC_MANAGERS:
        access = attrs.get("Pub_Access")
        if access == OPEN_ACCESS:
            return PUBLIC_MANAGERS[manager]
        if access in CLOSED_ACCESS:
            return "restricted"
        return "unverified"  # unknown or missing access is never reported as open
    return "restricted"


def _classify(features):
    """Combine every polygon at the point. Safety first: any restricted polygon wins."""
    if not features:
        return {"status": "unverified", "unit_name": None}
    statuses = [_classify_feature(f) for f in features]
    if "restricted" in statuses:
        status = "restricted"
    elif all(s.startswith("public") for s in statuses):
        status = statuses[0]
    else:
        status = "unverified"
    unit_name = next((f.get("Unit_Nm") for f, s in zip(features, statuses) if s == status), None)
    return {"status": status, "unit_name": unit_name}


def check_land_status(lat, lon):
    """Point-in-polygon lookup against USGS PAD-US. Returns {"status", "unit_name"}.

    status is one of public_blm, public_usfs, restricted, unverified, or unavailable (the service
    failed). "unavailable" is never cached, so the next request tries again.
    """
    # Round once (~1 m) and use the rounded point for BOTH the cache key and the upstream query.
    lat, lon = round(lat, LAND_PLACES), round(lon, LAND_PLACES)
    key = _key("land", lat, lon, LAND_PLACES)
    cached = cache.get(key)
    if cached is not None:
        return cached

    params = {
        "geometry": f"{lon:.{LAND_PLACES}f},{lat:.{LAND_PLACES}f}",  # ArcGIS wants x,y = longitude,latitude
        "geometryType": "esriGeometryPoint",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "Mang_Name,Des_Tp,Unit_Nm,Pub_Access",
        "returnGeometry": "false",
        "f": "json",
    }
    try:
        payload = _get_json(PADUS_URL, params)
        if "error" in payload:  # ArcGIS reports many failures as HTTP 200 + an error object
            raise ValueError(f"ArcGIS error: {payload['error']}")
        features = [item["attributes"] for item in payload["features"]]
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logger.warning("PAD-US lookup failed (%s)", type(exc).__name__)
        return {"status": "unavailable", "unit_name": None}

    result = _classify(features)
    cache.set(key, result, LAND_TTL)
    return result


def describe_point(lat, lon):
    """The server-verified facts stored on a Basecamp."""
    return {
        "elevation_ft": get_elevation_ft(lat, lon),
        "land_status": check_land_status(lat, lon)["status"],
    }


def resolve_location(query):
    """Everything the Add Basecamp form needs to preview: where it is, how high, who owns it."""
    lat, lon, label = coordinates_for(query)
    land = check_land_status(lat, lon)
    return {
        "query": query,
        "label": label,
        "latitude": lat,
        "longitude": lon,
        "elevation_ft": get_elevation_ft(lat, lon),
        "land_status": land["status"],
        "land_unit_name": land["unit_name"],
    }

# ---------------------------------------------------------------------------------------------
# Weather: current conditions + 7-day forecast (Open-Meteo, free, no key)
# ---------------------------------------------------------------------------------------------
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CONDITIONS_TTL = 60 * 60  # forecasts change slowly: 1 hour
CONDITIONS_PLACES = 2  # ~1 km: weather models are coarser than that, so nearby camps share an entry
GUST_ADVISORY_MPH = 30
FREEZE_ADVISORY_F = 32


def compute_advisory(days):
    """Decide the amber banner. Uses the same rounded numbers the user sees, so the page can never
    show "30 mph" with no warning, or a warning for a number below the threshold."""
    windy = [d for d in days if d["gust_mph"] >= GUST_ADVISORY_MPH]
    freezing = [d for d in days if d["low_f"] <= FREEZE_ADVISORY_F]
    worst_wind = max(windy, key=lambda d: d["gust_mph"], default=None)
    coldest = min(freezing, key=lambda d: d["low_f"], default=None)

    reasons = []
    if worst_wind:
        reasons.append("high_wind")
    if coldest:
        reasons.append("freezing")
    return {
        "active": bool(reasons),
        "reasons": reasons,
        "peak_gust_mph": worst_wind["gust_mph"] if worst_wind else None,
        "peak_gust_date": worst_wind["date"] if worst_wind else None,
        "lowest_low_f": coldest["low_f"] if coldest else None,
        "lowest_low_date": coldest["date"] if coldest else None,
    }


def _parse_conditions(payload):
    current = payload["current"]
    daily = payload["daily"]
    days = []
    for i, date in enumerate(daily["time"]):
        low = round(daily["temperature_2m_min"][i])
        gust = round(daily["wind_gusts_10m_max"][i])
        days.append(
            {
                "date": str(date),
                "weather_code": int(daily["weather_code"][i]),
                "high_f": round(daily["temperature_2m_max"][i]),
                "low_f": low,
                "wind_mph": round(daily["wind_speed_10m_max"][i]),
                "gust_mph": gust,
                "precip_in": round(float(daily["precipitation_sum"][i]), 2),
                "high_wind": gust >= GUST_ADVISORY_MPH,
                "freezing": low <= FREEZE_ADVISORY_F,
            }
        )
    if not days:
        raise ValueError("no forecast days")
    return {
        "current": {
            "temp_f": round(current["temperature_2m"]),
            "wind_mph": round(current["wind_speed_10m"]),
            "gust_mph": round(current["wind_gusts_10m"]),
        },
        "daily": days,
        "advisory": compute_advisory(days),
    }


def get_conditions(lat, lon):
    """Current conditions + 7-day forecast in °F / mph / inches. Raises ExternalServiceError if the
    weather service fails, and never caches a failure."""
    # Round once and use the rounded point for BOTH the cache key and the upstream query.
    # "+ 0.0" turns -0.0 into 0.0 so a point just below zero shares the cell with one just above.
    lat, lon = round(lat, CONDITIONS_PLACES) + 0.0, round(lon, CONDITIONS_PLACES) + 0.0
    key = _key("conditions", lat, lon, CONDITIONS_PLACES)
    cached = cache.get(key)
    if cached is not None:
        return cached

    params = {
        "latitude": f"{lat:.{CONDITIONS_PLACES}f}",
        "longitude": f"{lon:.{CONDITIONS_PLACES}f}",
        "current": "temperature_2m,wind_speed_10m,wind_gusts_10m",
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "wind_speed_10m_max,wind_gusts_10m_max,precipitation_sum"
        ),
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "auto",  # dates are the camp's local calendar days
        "forecast_days": 7,
    }
    try:
        result = _parse_conditions(_get_json(OPEN_METEO_FORECAST_URL, params))
    except (
        requests.RequestException, ValueError, KeyError, IndexError, TypeError, OverflowError,
    ) as exc:
        logger.warning("Open-Meteo forecast failed (%s)", type(exc).__name__)
        raise ExternalServiceError("weather unavailable") from exc

    cache.set(key, result, CONDITIONS_TTL)
    return result

