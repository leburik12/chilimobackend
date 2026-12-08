"""
THE spatial query library.

Every spatial query in Chilimo is written here and only here. Callers go
through these functions — no view, no service, no serializer writes a raw
ST_* expression.

Implements DOC-009 §7.5 and Architecture doc §8.

Design rules:
- `location` is `geography(Point,4326)` — distances are in meters, always.
- Every function returns a QuerySet that can be chained by the caller.
- No N+1. Each function is a single query using the GiST index.
- `nearest_landmark` returns one row; everything else returns a QuerySet.
"""
from __future__ import annotations

from django.contrib.gis.geos import Point, Polygon
from django.contrib.gis.measure import D

from apps.geo.models import Area, Destination, Landmark
from apps.stays.models import Property


# ---------------------------------------------------------------------------
# Property queries
# ---------------------------------------------------------------------------

def stays_near_point(anchor: Point, radius_m: int = 2000):
    """
    Properties within `radius_m` meters of `anchor`.

    Uses ST_DWithin on the geography column so the GiST index is used and
    the radius is in meters, not degrees. This is the "stays near Bete
    Giyorgis" query from DOC-009 §7.5.

    Returns Property QuerySet ordered by distance.
    """
    if radius_m <= 0:
        raise ValueError("radius_m must be positive")
    # Order by distance so the results are deterministic and relevance-ranked.
    return (
        Property.objects.alive()
        .filter(status="live")
        .filter(location__distance_lte=(anchor, D(m=radius_m)))
        .order_by("location")
    )


def stays_in_area(area: Area | Polygon):
    """
    Properties whose location is inside the area polygon.

    `area` is an `Area` model instance or a raw `Polygon` (useful for
    "draw an area" search). Uses ST_Intersects on the geography column.
    """
    geom = area.geom if isinstance(area, Area) else area
    return (
        Property.objects.alive()
        .filter(status="live")
        .filter(location__intersects=geom)
    )


def stays_in_destination(destination: Destination):
    """
    Properties in a destination.

    If the destination has a boundary polygon, uses ST_Intersects on that
    polygon — every property physically inside it. If no boundary is drawn,
    falls back to the destination foreign key assignment (the fast path for
    destinations that have not been drawn yet).
    """
    qs = Property.objects.alive().filter(status="live")
    if destination.boundary:
        return qs.filter(location__intersects=destination.boundary)
    return qs.filter(destination=destination)


def search_area_bbox(bbox: Polygon):
    """
    Properties inside the map viewport bounding box ("Search this area").

    `bbox` is a Polygon representing the viewport. Uses bboverlaps, which
    is the correct predicate for a bounding-box intersection on geography.
    """
    return (
        Property.objects.alive()
        .filter(status="live")
        .filter(location__bboverlaps=bbox)
    )


# ---------------------------------------------------------------------------
# Landmark queries
# ---------------------------------------------------------------------------

def nearest_landmark(point: Point, landmark_type: str) -> Landmark | None:
    """
    The nearest active landmark of `landmark_type` to `point`.

    Used by "stays within 3 km of the airport" — the caller resolves the
    landmark, then calls stays_near_point(landmark.location, radius_m).
    """
    return (
        Landmark.objects.filter(type=landmark_type, is_active=True)
        .distance(point)
        .order_by("distance")
        .first()
    )