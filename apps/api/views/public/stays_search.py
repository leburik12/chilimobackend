"""
GET /api/v1/stays/search — the customer search endpoint.

Query params:
    anchor_lat, anchor_lng     — point anchor (for "near me")
    destination                — destination slug (alternative to anchor)
    radius_m                   — search radius in meters (default 5000)
    checkin, checkout          — ISO dates (required)
    adults                     — int (default 2)
    children                   — int (default 0)
    stars_min                  — int (optional)
    family                     — property family code (optional)
    amenities                  — comma-separated amenity codes (optional)
    q                          — text query (optional)

Response: {"data": [...cards], "meta": {...}}
"""

from __future__ import annotations

from datetime import date

from django.contrib.gis.geos import Point
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.stays.read import (
    PropertyCardSerializer,
    SearchMetaSerializer,
)
from apps.geo.models import Destination
from apps.stays.selectors.property_cards import build_search_cards


class StaysSearchView(APIView):
    authentication_classes = []
    permission_classes = []  # public endpoint

    def get(self, request):
        params = request.query_params

        # ---- Parse and validate input ----
        try:
            checkin = _parse_date(params.get("checkin"))
            checkout = _parse_date(params.get("checkout"))
        except ValueError as e:
            return _error("INVALID_DATE", str(e), status.HTTP_400_BAD_REQUEST)

        if checkin is None or checkout is None:
            return _error(
                "MISSING_DATES",
                "checkin and checkout are required (ISO dates).",
                status.HTTP_400_BAD_REQUEST,
            )
        if checkin >= checkout:
            return _error(
                "INVALID_DATES",
                "checkin must be strictly before checkout.",
                status.HTTP_400_BAD_REQUEST,
            )

        try:
            adults = int(params.get("adults", "2"))
            children = int(params.get("children", "0"))
            radius_m = int(params.get("radius_m", "5000"))
            stars_min = int(params["stars_min"]) if "stars_min" in params else None
        except ValueError:
            return _error(
                "INVALID_INPUT",
                "adults, children, radius_m, stars_min must be integers.",
                status.HTTP_400_BAD_REQUEST,
            )

        # ---- Resolve the anchor ----
        anchor = None
        anchor_echo = None
        if "anchor_lat" in params and "anchor_lng" in params:
            try:
                lat = float(params["anchor_lat"])
                lng = float(params["anchor_lng"])
            except ValueError:
                return _error(
                    "INVALID_ANCHOR",
                    "anchor_lat/lng must be floats.",
                    status.HTTP_400_BAD_REQUEST,
                )
            anchor = Point(lng, lat, srid=4326)
            anchor_echo = {"lat": lat, "lng": lng}
        elif "destination" in params:
            dest = get_object_or_404(
                Destination, slug=params["destination"], deleted_at__isnull=True
            )
            anchor_echo = {"destination_slug": dest.slug}
            destination = dest
        else:
            return _error(
                "MISSING_ANCHOR",
                "Provide either anchor_lat+anchor_lng or destination.",
                status.HTTP_400_BAD_REQUEST,
            )

        # ---- Build filters ----
        filters = {
            "stars_min": stars_min,
            "family": params.get("family"),
            "amenities": (
                params["amenities"].split(",") if "amenities" in params else None
            ),
            "q": params.get("q"),
        }

        # ---- Run the two-step search ----
        if anchor is not None:
            cards = build_search_cards(
                anchor=anchor,
                radius_m=radius_m,
                checkin=checkin,
                checkout=checkout,
                adults=adults,
                children=children,
                filters=filters,
            )
        else:
            cards = build_search_cards(
                anchor=None,
                destination=destination,
                checkin=checkin,
                checkout=checkout,
                adults=adults,
                children=children,
                filters=filters,
            )

        # ---- Serialize and return ----
        serializer = PropertyCardSerializer(cards, many=True)
        meta = SearchMetaSerializer(
            {
                "count": len(cards),
                "checkin": checkin,
                "checkout": checkout,
                "adults": adults,
                "children": children,
                "anchor": anchor_echo,
                "radius_m": radius_m if anchor else None,
            }
        )
        return Response({"data": serializer.data, "meta": meta.data})


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as e:
        raise ValueError(f"Invalid date '{value}': expected YYYY-MM-DD.") from e


def _error(code: str, message: str, http_status: int) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": {}}},
        status=http_status,
    )
