"""Pin cleanup when a basecamp is deleted.

The rule: delete the owner's pins that are within 10 miles of the basecamp being deleted, EXCEPT pins
that are also within 10 miles of another basecamp the owner still has. Only ever the owner's pins.
"""

import math

from basecamps.models import Basecamp

from .models import Pin

CLEANUP_RADIUS_MI = 10
EARTH_RADIUS_MI = 3958.8
MILES_PER_DEGREE_LAT = 69.1


def miles_between(lat1, lon1, lat2, lon2):
    """Great-circle (haversine) distance in miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_lat, d_lon = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(a))


def pins_to_delete(basecamp):
    """Ids of the pins that would go with `basecamp`."""
    lat, lon = float(basecamp.latitude), float(basecamp.longitude)
    # Step 1, cheap: a bounding box the database can use its index for (with a 5% safety margin).
    d_lat = CLEANUP_RADIUS_MI * 1.05 / MILES_PER_DEGREE_LAT
    d_lon = CLEANUP_RADIUS_MI * 1.05 / (MILES_PER_DEGREE_LAT * max(math.cos(math.radians(lat)), 0.01))
    nearby = Pin.objects.filter(
        user_id=basecamp.user_id,
        latitude__range=(lat - d_lat, lat + d_lat),
        longitude__range=(lon - d_lon, lon + d_lon),
    )
    others = [
        (float(a), float(b))
        for a, b in Basecamp.objects.filter(user_id=basecamp.user_id)
        .exclude(pk=basecamp.pk)
        .values_list("latitude", "longitude")
    ]
    doomed = []
    for pin in nearby:
        p_lat, p_lon = float(pin.latitude), float(pin.longitude)
        if miles_between(p_lat, p_lon, lat, lon) > CLEANUP_RADIUS_MI:
            continue  # inside the box but outside the circle
        if any(miles_between(p_lat, p_lon, o_lat, o_lon) <= CLEANUP_RADIUS_MI for o_lat, o_lon in others):
            continue  # still near a basecamp the owner keeps
        doomed.append(pin.pk)
    return doomed


def delete_pins_for(basecamp):
    """Delete them and return how many went."""
    ids = pins_to_delete(basecamp)
    Pin.objects.filter(user_id=basecamp.user_id, pk__in=ids).delete()  # owner filter again: defense in depth
    return len(ids)
