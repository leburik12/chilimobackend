"""
Admin approval endpoints.

GET   /api/v1/admin/approvals                  — queue
GET   /api/v1/admin/approvals/{id}             — one submission
POST  /api/v1/admin/approvals/{id}/approve     — approve
POST  /api/v1/admin/approvals/{id}/request-changes  — request changes
POST  /api/v1/admin/approvals/{id}/reject      — reject

All require SA, PSM, or CO (SA via the automatic SA override in IsStaff).
"""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.admin.approval import (
    ApproveRequestSerializer,
    RejectSerializer,
    RequestChangesSerializer,
    SubmittedPropertyCardSerializer,
)
from apps.stays.selectors.admin_queue import get_submitted, list_submitted
from apps.stays.services.admin_approval import (
    ApprovalError,
    InvalidStateError,
    approve,
    reject,
    request_changes,
)
from core.permissions.staff import IsStaff

REVIEW_ROLES = ("PSM", "CO")  # SA is added automatically by IsStaff


class ApprovalQueueView(APIView):
    permission_classes = [IsStaff(*REVIEW_ROLES)]

    def get(self, request):
        country = request.query_params.get("country") or None
        qs = list_submitted(country=country)[:100]
        cards = [
            {
                "id": p.id,
                "slug": p.slug,
                "name": p.name,
                "country": p.country,
                "partner_name": p.partner.legal_name,
                "partner_status": p.partner.status,
                "destination_name": p.destination.name,
                "type_code": p.type.code,
                "family_code": p.family.code,
                "status": p.status,
                "submitted_at": p.updated_at,
            }
            for p in qs
        ]
        return Response(
            {"data": SubmittedPropertyCardSerializer(cards, many=True).data}
        )


class ApprovalDetailView(APIView):
    permission_classes = [IsStaff(*REVIEW_ROLES)]

    def get(self, request, property_id):
        try:
            prop = get_submitted(property_id=property_id)
        except Exception:
            return _not_found(property_id)
        return Response(
            {
                "data": {
                    "id": prop.id,
                    "slug": prop.slug,
                    "name": prop.name,
                    "country": prop.country,
                    "partner_name": prop.partner.legal_name,
                    "destination_name": prop.destination.name,
                    "type_code": prop.type.code,
                    "family_code": prop.family.code,
                    "status": prop.status,
                    "submitted_at": prop.updated_at,
                    "content": [
                        {
                            "locale": c.locale,
                            "summary": c.summary,
                            "description": c.description,
                        }
                        for c in prop.content.all()
                    ],
                    "photo_count": prop.photos.count(),
                    "room_type_count": prop.room_types.count(),
                }
            }
        )


class ApproveView(APIView):
    permission_classes = [IsStaff(*REVIEW_ROLES)]

    def post(self, request, property_id):
        ser = ApproveRequestSerializer(data=request.data)
        if not ser.is_valid():
            return _validation_error(ser)
        try:
            prop = get_submitted(property_id=property_id)
        except Exception:
            return _not_found(property_id)
        try:
            prop = approve(
                prop=prop, actor=request.user, reason=ser.validated_data["reason"]
            )
        except InvalidStateError as e:
            return _error("STATE_ERROR", str(e), status.HTTP_409_CONFLICT)
        except ApprovalError as e:
            return _error("APPROVAL_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "data": {
                    "id": prop.id,
                    "status": prop.status,
                    "quality_score": prop.quality_score,
                    "go_live_at": prop.go_live_at,
                }
            }
        )


class RequestChangesView(APIView):
    permission_classes = [IsStaff(*REVIEW_ROLES)]

    def post(self, request, property_id):
        ser = RequestChangesSerializer(data=request.data)
        if not ser.is_valid():
            return _validation_error(ser)
        try:
            prop = get_submitted(property_id=property_id)
        except Exception:
            return _not_found(property_id)
        try:
            prop = request_changes(
                prop=prop, actor=request.user, reason=ser.validated_data["reason"]
            )
        except InvalidStateError as e:
            return _error("STATE_ERROR", str(e), status.HTTP_409_CONFLICT)
        except ApprovalError as e:
            return _error("APPROVAL_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
        return Response({"data": {"id": prop.id, "status": prop.status}})


class RejectView(APIView):
    permission_classes = [IsStaff(*REVIEW_ROLES)]

    def post(self, request, property_id):
        ser = RejectSerializer(data=request.data)
        if not ser.is_valid():
            return _validation_error(ser)
        try:
            prop = get_submitted(property_id=property_id)
        except Exception:
            return _not_found(property_id)
        try:
            prop = reject(
                prop=prop,
                actor=request.user,
                reason_code=ser.validated_data["reason_code"],
                reason_text=ser.validated_data.get("reason_text", ""),
            )
        except InvalidStateError as e:
            return _error("STATE_ERROR", str(e), status.HTTP_409_CONFLICT)
        except ApprovalError as e:
            return _error("APPROVAL_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
        return Response({"data": {"id": prop.id, "status": prop.status}})


def _not_found(property_id) -> Response:
    return _error(
        "NOT_FOUND",
        f"No submitted property with id '{property_id}'.",
        status.HTTP_404_NOT_FOUND,
    )


def _validation_error(ser) -> Response:
    return Response(
        {
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Invalid request.",
                "fields": ser.errors,
            }
        },
        status=status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


def _error(code: str, message: str, http_status: int) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": {}}},
        status=http_status,
    )
