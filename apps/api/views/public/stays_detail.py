"""
GET /api/v1/stays/<slug> — one property in full detail.

Query params:
    checkin, checkout          — ISO dates (required for rates)
    adults                     — int (default 2)
    children                   — int (default 0)
"""

from datetime import date

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.stays.detail import PropertyDetailSerializer
from apps.stays.models import Property
from apps.stays.selectors.property_detail import (
    get_nearby_landmarks,
    get_property_detail,
    get_room_rates,
)


class StaysDetailView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request, slug: str):
        params = request.query_params

        try:
            checkin = (
                date.fromisoformat(params["checkin"]) if "checkin" in params else None
            )
            checkout = (
                date.fromisoformat(params["checkout"]) if "checkout" in params else None
            )
            adults = int(params.get("adults", "2"))
            children = int(params.get("children", "0"))
        except (KeyError, ValueError):
            return _error(
                "INVALID_INPUT",
                "Invalid checkin/checkout/adults/children.",
                status.HTTP_400_BAD_REQUEST,
            )

        try:
            prop = get_property_detail(slug=slug, locale=request.locale)
        except Property.DoesNotExist:
            return _error(
                "NOT_FOUND",
                f"No property with slug '{slug}'.",
                status.HTTP_404_NOT_FOUND,
            )

        rooms = []
        if checkin and checkout:
            if checkin >= checkout:
                return _error(
                    "INVALID_DATES",
                    "checkin must be before checkout.",
                    status.HTTP_400_BAD_REQUEST,
                )
            rooms = get_room_rates(
                prop=prop,
                checkin=checkin,
                checkout=checkout,
                adults=adults,
                children=children,
            )

        payload = _shape_property(prop, rooms, get_nearby_landmarks(prop))
        return Response({"data": PropertyDetailSerializer(payload).data})


def _shape_property(prop: Property, rooms: list, landmarks: list) -> dict:
    return {
        "id": prop.id,
        "slug": prop.slug,
        "name": prop.name,
        "name_am": prop.name_am,
        "type": prop.type.code if prop.type else None,
        "family": prop.family.code if prop.family else None,
        "star_rating": prop.star_rating,
        "star_source": prop.star_source,
        "destination": {
            "slug": prop.destination.slug,
            "name": prop.destination.name,
            "country": prop.destination.country,
        },
        "country": prop.country,
        "city": prop.city,
        "location": {"lat": prop.location.y, "lng": prop.location.x},
        "location_accuracy_m": prop.location_accuracy_m,
        "contract_currency": prop.contract_currency,
        "quality_score": prop.quality_score,
        "content": [
            {
                "locale": c.locale,
                "summary": c.summary,
                "description": c.description,
                "neighbourhood": c.neighbourhood,
            }
            for c in prop.content.all()
        ],
        "amenities": [
            {"code": a.term.code, "label": a.term.label_en}
            for a in prop.amenities.all()
        ],
        "fees": [
            {
                "fee_type": f.fee_type,
                "label": f.label,
                "basis": f.basis,
                "amount_minor": f.amount_minor,
                "currency": f.currency,
            }
            for f in prop.fees.all()
        ],
        "photos": [
            {
                "storage_key": p.media.storage_key,
                "storage_bucket": p.media.storage_bucket,
            }
            for p in prop.photos.all()
            if p.media
        ],
        "rooms": rooms,
        "nearby_landmarks": landmarks,
    }


def _error(code: str, message: str, http_status: int) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": {}}},
        status=http_status,
    )
