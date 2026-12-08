"""
POST /api/v1/stays/<slug>/book — create a booking and hold inventory.

Body (JSON):
    room_type_id, rate_plan_id, checkin, checkout,
    adults, children, guest_email, guest_phone, lead_guest_name

Response: {"data": {...order ref, hold ids, price breakdown}}

The holds are 15-min TTL. Payment confirmation is a separate endpoint
that calls confirm_hold().
"""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.stays.booking import (
    BookStayRequestSerializer,
    BookStayResponseSerializer,
)
from apps.stays.services.booking import (
    BookingConflictError,
    BookingError,
    create_stay_booking,
)


class StayBookView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request, slug: str):
        ser = BookStayRequestSerializer(data=request.data)
        if not ser.is_valid():
            return Response(
                {
                    "error": {
                        "code": "VALIDATION_ERROR",
                        "message": "Invalid booking request.",
                        "fields": ser.errors,
                    }
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        try:
            result = create_stay_booking(property_slug=slug, **ser.validated_data)
        except BookingConflictError as e:
            return Response(
                {"error": {"code": "CONFLICT", "message": str(e), "fields": {}}},
                status=status.HTTP_409_CONFLICT,
            )
        except BookingError as e:
            return Response(
                {"error": {"code": "BOOKING_ERROR", "message": str(e), "fields": {}}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"data": BookStayResponseSerializer(result).data},
            status=status.HTTP_201_CREATED,
        )
