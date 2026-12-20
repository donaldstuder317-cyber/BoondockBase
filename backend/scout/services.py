"""Server-side clients for the three free external APIs. Every call has a timeout and a Redis cache."""

import json
import logging
import math
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, wait

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

TIMEOUT = (3.05, 10)  # (connect, read) seconds. Never call an outside API without a timeout.

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
# Photon (OpenStreetMap data) matches partial words, so it powers type-ahead. Nominatim does not.
PHOTON_URL = "https://photon.komoot.io/api/"
US_BBOX = "-179.2,18.8,-66.9,71.5"  # US incl. Alaska and Hawaii; neighbours are filtered out by country code
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
PADUS_URL = (
    "https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/"
    "Manager_Name_PADUS/FeatureServer/0/query"
)

GEOCODE_TTL = 60 * 60 * 24  # 24 hours
GEOCODE_MISS_TTL = 60 * 60  # remember "not found" for an hour so junk queries don't hammer Nominatim
NOMINATIM_MIN_INTERVAL = 1  # seconds. Nominatim's usage policy: at most 1 request/second per app.
NOMINATIM_GATE_WAIT_S = 3  # a request that loses the gate waits this long for it, instead of failing at once
NOMINATIM_GATE_POLL_S = 0.1
SUGGEST_TTL = 60 * 60 * 6  # place suggestions change rarely
SUGGEST_LIMIT = 5
SUGGEST_FETCH = 10  # ask for extra: results outside the US are dropped
SUGGEST_MIN_CHARS = 3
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
    """GET with a timeout, no redirects and a hard cap on the body. Raises requests/ValueError on any problem."""
    response = requests.get(
        url, params=params, headers=headers, timeout=TIMEOUT, allow_redirects=False, stream=True
    )
    try:
        response.raise_for_status()  # a 3xx body is never valid JSON, so it fails below as ValueError
        declared = response.headers.get("Content-Length")
        if isinstance(declared, str) and declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
            raise ValueError("response too large")
        return json.loads(_read_capped(response), parse_constant=_reject_constant)
    finally:
        response.close()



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


def _acquire_nominatim_slot():
    """App-wide "one Nominatim request per second" slot (all users share one outbound IP).

    Waits briefly for it instead of failing, so two people typing at once don't see "busy"."""
    deadline = time.monotonic() + NOMINATIM_GATE_WAIT_S
    while not cache.add("nominatim:slot", 1, NOMINATIM_MIN_INTERVAL):
        if time.monotonic() >= deadline:
            raise ExternalServiceError("geocoder busy")
        time.sleep(NOMINATIM_GATE_POLL_S)


def suggest_places(query):
    """Up to 5 US place matches (Photon) for text typed so far: [{"label", "latitude", "longitude"}].

    Typed coordinates are echoed back without a network call. Results (including "nothing") are cached.
    """
    normalized = " ".join(query.lower().split())
    if len(normalized) < SUGGEST_MIN_CHARS:
        return []
    coords = parse_coordinates(normalized)
    if coords:
        lat, lon = round(coords[0], 6), round(coords[1], 6)
        return [{"label": f"{lat:.4f}, {lon:.4f}", "latitude": lat, "longitude": lon}]

    key = f"suggest:{normalized}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    try:
        payload = _get_json(
            PHOTON_URL,
            {"q": normalized, "limit": SUGGEST_FETCH, "lang": "en", "bbox": US_BBOX},
            {"User-Agent": settings.APP_USER_AGENT},
        )
        features = payload["features"]
        if not isinstance(features, list):
            raise ValueError("unexpected suggest payload")
        suggestions, seen = [], set()
        for feature in features:
            props = feature["properties"]
            if props.get("countrycode") != "US":
                continue
            lon, lat = (round(float(v), 6) for v in feature["geometry"]["coordinates"][:2])
            label = _suggestion_label(props)
            if not label or not _valid_point(lat, lon) or label in seen:
                continue
            seen.add(label)
            suggestions.append({"label": label, "latitude": lat, "longitude": lon})
            if len(suggestions) == SUGGEST_LIMIT:
                break
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        logger.warning("Photon suggest failed (%s)", type(exc).__name__)
        raise ExternalServiceError("suggestions unavailable") from exc

    cache.set(key, suggestions, SUGGEST_TTL)
    return suggestions


def _suggestion_label(props):
    """'Flagstaff, Coconino, Arizona' from a Photon result's properties."""
    parts = []
    for field in ("name", "street", "county", "state"):
        value = props.get(field)
        if isinstance(value, str) and value.strip() and value.strip() not in parts:
            parts.append(value.strip())
    label = ", ".join(parts)
    postcode = props.get("postcode")
    if label and isinstance(postcode, str) and postcode.strip():
        label += f" {postcode.strip()}"
    return label[:200]


def geocode(query):
    """ZIP code or place name -> {"lat", "lon", "label"} via Nominatim (US only, cached 24h)."""
    normalized = " ".join(query.lower().split())
    key = f"geocode:{normalized}"
    cached = cache.get(key)
    if cached is not None:
        if cached.get("not_found"):
            raise LocationNotFound(normalized)
        return cached

    _acquire_nominatim_slot()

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


# ---------------------------------------------------------------------------------------------
# Scout: discover nearby dispersed camp sites (OpenStreetMap Overpass)
# ---------------------------------------------------------------------------------------------
OVERPASS_TOTAL_BUDGET_S = 25  # stop trying further endpoints once this much time has been spent
OVERPASS_TIMEOUT = (3.05, 15)  # connect, read. Overpass is slow when busy, but never wait forever.
OVERPASS_TTL = 60 * 60 * 12  # 12 hours
OVERPASS_STALE_TTL = 60 * 60 * 24 * 7  # a last-known-good copy, served ONLY if every endpoint fails
OVERPASS_MIN_INTERVAL = 2  # seconds between upstream attempts, app-wide (be polite to a free service)
DISCOVER_RADIUS_M = 40234  # 25 miles
DISCOVER_RADIUS_MILES = 25
DISCOVER_PLACES = 2  # cache cell of ~1 km
MAX_CACHED_SITES = 80
MAX_SITES = 30  # returned to the browser, nearest first
SITE_DEDUPE_M = 25
OVERPASS_GATE_WAIT_S = 2.5  # a request that loses the gate waits this long for it, instead of failing
OVERPASS_GATE_POLL_S = 0.1
OSM_ID_MAX_DIGITS = 15  # the basecamp serializer accepts at most this many, so never emit more
LAND_WORKERS = 6  # ONE shared pool per process, so total land-check threads are bounded
LAND_DEADLINE_S = 12
LAND_FAIL_TTL = 60  # a failed land check is remembered briefly so an outage isn't retried every search
ELEVATION_BATCH = 100  # Open-Meteo accepts up to 100 points per request
EARTH_RADIUS_MI = 3958.8
METERS_PER_MILE = 1609.344
DEFAULT_SITE_NAME = "Dispersed campsite"
BLOCKED_ACCESS = {"private", "no"}
ALLOWED_VEHICLE = {"yes", "designated", "permissive", "destination"}
BLOCKED_VEHICLE = {"no", "private"}
UNAVAILABLE_LAND = {"status": "unavailable", "unit_name": None}


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_phi, d_lambda = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(a))


def _vehicle_access(tags):
    value = tags.get("motor_vehicle") or tags.get("motorcar")
    if not isinstance(value, str):
        return "unknown"
    if value in ALLOWED_VEHICLE:
        return "yes"
    if value in BLOCKED_VEHICLE:
        return "no"
    return "unknown"


def _clean_name(value):
    """Display text written by strangers: drop control, format (bidi override) and other invisible
    characters, collapse whitespace, cap the length. React already escapes it; this stops spoofing."""
    if not isinstance(value, str):
        return ""
    kept = (
        " " if ch in "\t\n\r" else ch
        for ch in value
        if ch in "\t\n\r" or not unicodedata.category(ch).startswith(("C", "Z")) or ch == " "
    )
    return " ".join("".join(kept).split())[:100]


def _number(value):
    """A real JSON number. Rejects bools, strings and containers; float() would accept some of them."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("not a number")
    return value


def _dedupe(sites):
    """Drop sites within 25 m of one already kept (OSM often maps one camp as several elements)."""
    kept = []
    for site in sites:
        near = any(
            haversine_miles(site["latitude"], site["longitude"], k["latitude"], k["longitude"])
            * METERS_PER_MILE
            <= SITE_DEDUPE_M
            for k in kept
        )
        if not near:
            kept.append(site)
    return kept


def _parse_site(element):
    """One Overpass element -> a site dict, or None. Raises only the exceptions _parse_sites catches."""
    kind = element["type"]
    if kind not in ("node", "way"):
        return None
    osm_number = _number(element["id"])
    if not isinstance(osm_number, int) or not 0 < osm_number < 10**OSM_ID_MAX_DIGITS:
        return None
    tags = element.get("tags") or {}
    if not isinstance(tags, dict):
        return None
    point = element if kind == "node" else element["center"]
    lat, lon = float(_number(point["lat"])), float(_number(point["lon"]))
    access = tags.get("access")
    if not _valid_point(lat, lon) or (isinstance(access, str) and access in BLOCKED_ACCESS):
        return None
    return {
        "id": f"{kind}/{osm_number}",
        "name": _clean_name(tags.get("name")) or DEFAULT_SITE_NAME,
        "latitude": round(lat, 6),
        "longitude": round(lon, 6),
        "vehicle_access": _vehicle_access(tags),
    }


def _parse_sites(elements):
    """Overpass elements -> a clean, small list of sites. Anything odd is skipped, never trusted."""
    sites = []
    for element in elements:
        try:
            site = _parse_site(element)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue  # one bad element must never fail the whole search
        if site:
            sites.append(site)
    return _dedupe(sites)[:MAX_CACHED_SITES]


def _overpass_query(lat, lon):
    around = f"around:{DISCOVER_RADIUS_M},{lat:.5f},{lon:.5f}"
    return (
        "[out:json][timeout:15][maxsize:4000000];("
        f'node["tourism"="camp_site"]["fee"="no"]({around});'
        f'way["tourism"="camp_site"]["fee"="no"]({around});'
        f'node["tourism"="camp_site"]["backcountry"="yes"]({around});'
        f'way["tourism"="camp_site"]["backcountry"="yes"]({around});'
        ");out center 80;"
    )


def _reject_constant(name):
    raise ValueError(f"invalid JSON constant {name}")  # Python's json accepts Infinity/NaN; JSON doesn't


def _read_capped(response):
    """The body as bytes, never reading more than MAX_RESPONSE_BYTES (Content-Length may be absent)."""
    chunks, total = [], 0
    for chunk in response.iter_content(chunk_size=65536):
        total += len(chunk)
        if total > MAX_RESPONSE_BYTES:
            raise ValueError("response too large")
        chunks.append(chunk)
    return b"".join(chunks)


def _fetch_overpass(url, query):
    """POST one query. Raises requests/ValueError for every kind of "not a good answer"."""
    response = requests.post(
        url,
        data={"data": query},
        headers={"User-Agent": settings.APP_USER_AGENT},
        timeout=OVERPASS_TIMEOUT,
        allow_redirects=False,
        stream=True,  # so an endpoint can't make us buffer an unbounded body
    )
    try:
        response.raise_for_status()
        # Overpass reports many failures as HTTP 200 with an HTML page, so check what it really sent.
        if "json" not in str(response.headers.get("Content-Type", "")).lower():
            raise ValueError("Overpass returned a non-JSON body")
        declared = response.headers.get("Content-Length")
        if isinstance(declared, str) and declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
            raise ValueError("response too large")
        payload = json.loads(_read_capped(response), parse_constant=_reject_constant)
    finally:
        response.close()
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise ValueError("unexpected Overpass payload")
    remark = str(payload.get("remark", "")).lower()
    if "runtime error" in remark or "timed out" in remark:
        raise ValueError("Overpass reported a runtime error")  # partial results after a timeout
    return payload["elements"]


def _acquire_overpass_gate(key):
    """Take the app-wide "one upstream attempt per 2 s" slot, waiting briefly if someone else has it.

    Waiting (rather than failing) means one user's searches can't turn other users' searches into
    503s. While waiting we also watch for the same cell being filled by the request that holds the
    slot. Returns (got_slot, cached_sites_or_None).
    """
    deadline = time.monotonic() + OVERPASS_GATE_WAIT_S
    while True:
        if cache.add("overpass:slot", 1, OVERPASS_MIN_INTERVAL):
            return True, None
        cached = cache.get(key)
        if cached is not None:
            return False, cached
        if time.monotonic() >= deadline:
            return False, None
        time.sleep(OVERPASS_GATE_POLL_S)


def discover_sites(lat, lon):
    """Dispersed camp sites near a point. Returns (sites, stale).

    Cached 12 h per ~1 km cell. If every Overpass endpoint fails, a last-known-good copy (up to 7
    days old) is returned with stale=True; with no copy at all this raises ExternalServiceError.
    """
    lat, lon = round(lat, DISCOVER_PLACES) + 0.0, round(lon, DISCOVER_PLACES) + 0.0  # "+ 0.0": no -0.0
    key = _key("discover", lat, lon, DISCOVER_PLACES)
    cached = cache.get(key)
    if cached is not None:
        return cached, False

    sites = None
    got_slot, filled = _acquire_overpass_gate(key)  # app-wide gate on upstream attempts
    if filled is not None:
        return filled, False  # another request fetched this same cell while we waited
    if got_slot:
        query = _overpass_query(lat, lon)
        started = time.monotonic()
        for url in settings.OVERPASS_URLS:
            if time.monotonic() - started > OVERPASS_TOTAL_BUDGET_S:
                break  # a slow endpoint already used the budget: fall back to the stale copy or the error
            try:
                sites = _parse_sites(_fetch_overpass(url, query))
                break
            except (requests.RequestException, ValueError) as exc:
                logger.warning("Overpass endpoint failed (%s)", type(exc).__name__)


    if sites is None:
        stale = cache.get(f"{key}:stale")
        if stale is not None:
            return stale, True
        raise ExternalServiceError("map service busy")

    cache.set(key, sites, OVERPASS_TTL)
    cache.set(f"{key}:stale", sites, OVERPASS_STALE_TTL)
    return sites, False


def get_elevations_ft(points):
    """Elevations in feet for many (lat, lon) points using ONE Open-Meteo request per 100 points.

    Returns {(lat, lon): feet-or-None}. Cached per point; a point that can't be fetched is None.
    """
    result, missing = {}, []
    for lat, lon in points:
        cached = cache.get(_key("elevation", lat, lon))
        result[(lat, lon)] = cached
        if cached is None:
            missing.append((lat, lon))
    missing = list(dict.fromkeys(missing))

    for start in range(0, len(missing), ELEVATION_BATCH):
        chunk = missing[start : start + ELEVATION_BATCH]
        try:
            payload = _get_json(
                OPEN_METEO_ELEVATION_URL,
                {
                    "latitude": ",".join(f"{la:.4f}" for la, _ in chunk),
                    "longitude": ",".join(f"{lo:.4f}" for _, lo in chunk),
                },
            )
            meters = payload["elevation"]
            if len(meters) != len(chunk):
                raise ValueError("elevation count mismatch")
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            logger.warning("Open-Meteo batch elevation failed (%s)", type(exc).__name__)
            continue
        for point, value in zip(chunk, meters):
            try:
                feet = round(value * METERS_TO_FEET)
            except (TypeError, ValueError, OverflowError):
                continue  # one bad value only affects that one point
            result[point] = feet
            cache.set(_key("elevation", *point), feet, ELEVATION_TTL)
    return result


def _nearest(sites, lat, lon):
    """Add each site's distance from the search centre and keep the nearest MAX_SITES."""
    with_distance = [
        {**site, "distance_mi": round(haversine_miles(lat, lon, site["latitude"], site["longitude"]), 1)}
        for site in sites
    ]
    with_distance.sort(key=lambda site: site["distance_mi"])
    return with_distance[:MAX_SITES]


_land_pool = None
_land_pool_lock = threading.Lock()


def _get_land_pool():
    """One bounded pool per process (created on first use, so it never exists before a fork)."""
    global _land_pool
    with _land_pool_lock:
        if _land_pool is None:
            _land_pool = ThreadPoolExecutor(max_workers=LAND_WORKERS, thread_name_prefix="land")
        return _land_pool


def _land_fail_key(site):
    return _key("landfail", site["latitude"], site["longitude"], LAND_PLACES)


def _classify_sites(sites):
    """Land status for every site, in parallel. Returns {site id: {"status", "unit_name"}}.

    Each lookup is already cached and degrades to "unavailable" on its own; the deadline is a
    second safety net so one slow lookup can't hold up the whole search. A shared pool bounds the
    total threads however many searches run at once; a lookup that came back "unavailable" is
    remembered for LAND_FAIL_TTL seconds so an outage isn't hammered on every search. (These threads
    touch only Redis and the network, never the database, so they leave no connections behind.)
    """
    lands, futures = {}, {}
    pool = _get_land_pool()
    for site in sites:
        if cache.get(_land_fail_key(site)):
            lands[site["id"]] = UNAVAILABLE_LAND
        else:
            futures[pool.submit(check_land_status, site["latitude"], site["longitude"])] = site
    done, pending = wait(futures, timeout=LAND_DEADLINE_S)

    for future in pending:
        future.cancel()  # frees queued work; a lookup already running ends at its own timeout
        lands[futures[future]["id"]] = UNAVAILABLE_LAND
    for future in done:
        site = futures[future]
        try:
            lands[site["id"]] = future.result()
        except Exception as exc:  # noqa: BLE001 - one bad lookup must not break the search
            logger.warning("Land check failed in a worker (%s)", type(exc).__name__)
            lands[site["id"]] = UNAVAILABLE_LAND
        if lands[site["id"]].get("status") == "unavailable":
            cache.set(_land_fail_key(site), 1, LAND_FAIL_TTL)
    return lands


def discover(query):
    """Everything the Scout page needs for one search."""
    lat, lon, label = coordinates_for(query)  # LocationNotFound / ExternalServiceError pass through
    raw_sites, stale = discover_sites(lat, lon)  # ExternalServiceError if Overpass is down, no stale copy
    sites = _nearest(raw_sites, lat, lon)
    elevations = get_elevations_ft([(s["latitude"], s["longitude"]) for s in sites])
    lands = _classify_sites(sites)
    for site in sites:
        land = lands.get(site["id"], UNAVAILABLE_LAND)
        site["elevation_ft"] = elevations.get((site["latitude"], site["longitude"]))
        site["land_status"] = land["status"]
        site["land_unit_name"] = land["unit_name"]
    return {
        "query": query,
        "label": label,
        "center": {"latitude": lat, "longitude": lon},
        "radius_miles": DISCOVER_RADIUS_MILES,
        "stale": stale,
        "sites": sites,
    }


def inspect_point(lat, lon):
    """Land status and elevation for any single point (a tap on the map)."""
    land = check_land_status(lat, lon)
    return {
        "latitude": round(lat, 6),
        "longitude": round(lon, 6),
        "elevation_ft": get_elevation_ft(lat, lon),
        "land_status": land["status"],
        "land_unit_name": land["unit_name"],
    }
