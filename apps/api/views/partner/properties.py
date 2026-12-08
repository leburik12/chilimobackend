"""
Partner property endpoints. All require IsPartnerOwner.
"""

from django.contrib.gis.geos import Point
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.partner.property import (
    PropertyBriefSerializer,
    PropertyContentSerializer,
    PropertyCreateSerializer,
    PropertyUpdateSerializer,
)
from apps.stays.selectors.partner_listing import (
    get_partner_property,
    list_partner_properties,
)
from apps.stays.services.partner_listing import (
    ListingError,
    ListingStateError,
    create_draft,
    submit_for_review,
    update_content,
    update_draft,
)
from core.permissions.partner import IsPartnerOwner


def _partner_of(request):
    """Resolve the partner for the signed-in owner."""
    return (
        request.user.partner_memberships.filter(
            role="owner",
            revoked_at__isnull=True,
        )
        .first()
        .partner
    )


class PartnerPropertiesListCreateView(APIView):
    permission_classes = [IsPartnerOwner]

    def get(self, request):
        partner = _partner_of(request)
        props = list_partner_properties(partner=partner)
        payload = [
            {
                "id": p.id,
                "slug": p.slug,
                "name": p.name,
                "status": p.status,
                "quality_score": p.quality_score,
                "destination": {
                    "slug": p.destination.slug,
                    "name": p.destination.name,
                },
                "created_at": p.created_at,
                "updated_at": p.updated_at,
            }
            for p in props
        ]
        return Response({"data": PropertyBriefSerializer(payload, many=True).data})

    def post(self, request):
        partner = _partner_of(request)
        ser = PropertyCreateSerializer(data=request.data)
        if not ser.is_valid():
            return _validation_error(ser)
        d = ser.validated_data
        prop = create_draft(
            partner=partner,
            name=d["name"],
            type_id=d["type_id"],
            family_id=d["family_id"],
            country=d["country"],
            destination_id=d["destination_id"],
            location=Point(d["location_lng"], d["location_lat"], srid=4326),
        )
        return Response(
            {
                "data": PropertyBriefSerializer(
                    {
                        "id": prop.id,
                        "slug": prop.slug,
                        "name": prop.name,
                        "status": prop.status,
                        "quality_score": prop.quality_score,
                        "destination": {
                            "slug": prop.destination.slug,
                            "name": prop.destination.name,
                        },
                        "created_at": prop.created_at,
                        "updated_at": prop.updated_at,
                    }
                ).data
            },
            status=status.HTTP_201_CREATED,
        )


class PartnerPropertyDetailView(APIView):
    permission_classes = [IsPartnerOwner]

    def get(self, request, slug: str):
        partner = _partner_of(request)
        try:
            prop = get_partner_property(partner=partner, slug=slug)
        except Exception:
            return _not_found(slug)
        return Response(
            {
                "data": {
                    "id": prop.id,
                    "slug": prop.slug,
                    "name": prop.name,
                    "status": prop.status,
                    "quality_score": prop.quality_score,
                    "destination": {
                        "slug": prop.destination.slug,
                        "name": prop.destination.name,
                    },
                    "content": [
                        {
                            "locale": c.locale,
                            "summary": c.summary,
                            "description": c.description,
                            "neighbourhood": c.neighbourhood,
                        }
                        for c in prop.content.all()
                    ],
                }
            }
        )

    def patch(self, request, slug: str):
        partner = _partner_of(request)
        try:
            prop = get_partner_property(partner=partner, slug=slug)
        except Exception:
            return _not_found(slug)
        ser = PropertyUpdateSerializer(data=request.data, partial=True)
        if not ser.is_valid():
            return _validation_error(ser)
        try:
            prop = update_draft(prop=prop, data=ser.validated_data)
        except ListingStateError as e:
            return _error("STATE_ERROR", str(e), status.HTTP_409_CONFLICT)
        return Response(
            {
                "data": {
                    "id": prop.id,
                    "slug": prop.slug,
                    "name": prop.name,
                    "status": prop.status,
                }
            }
        )


class PartnerPropertyContentView(APIView):
    permission_classes = [IsPartnerOwner]

    def put(self, request, slug: str):
        partner = _partner_of(request)
        try:
            prop = get_partner_property(partner=partner, slug=slug)
        except Exception:
            return _not_found(slug)
        ser = PropertyContentSerializer(data=request.data)
        if not ser.is_valid():
            return _validation_error(ser)
        update_content(prop=prop, **ser.validated_data)
        return Response({"data": {"ok": True}})


class PartnerPropertySubmitView(APIView):
    permission_classes = [IsPartnerOwner]

    def post(self, request, slug: str):
        partner = _partner_of(request)
        try:
            prop = get_partner_property(partner=partner, slug=slug)
        except Exception:
            return _not_found(slug)
        try:
            prop = submit_for_review(prop=prop)
        except ListingStateError as e:
            return _error("STATE_ERROR", str(e), status.HTTP_409_CONFLICT)
        except ListingError as e:
            return _error("LISTING_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
        return Response({"data": {"status": prop.status}})


def _not_found(slug: str) -> Response:
    return _error(
        "NOT_FOUND", f"No property with slug '{slug}'.", status.HTTP_404_NOT_FOUND
    )


def _validation_error(ser) -> Response:
    return _error(
        "VALIDATION_ERROR",
        "Invalid request.",
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        fields=ser.errors,
    )


def _error(code, message, http_status, fields=None) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": fields or {}}},
        status=http_status,
    )
