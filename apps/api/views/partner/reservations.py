"""Partner reservations inbox. Requires IsPartnerOwner."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.partner.reservations import ReservationCardSerializer
from apps.bookings.models import StayBookingItem
from apps.stays.selectors.partner_listing import list_partner_reservations
from core.permissions.partner import IsPartnerOwner


class PartnerReservationsListView(APIView):
    permission_classes = [IsPartnerOwner]

    def get(self, request):
        partner = _partner_of(request)
        qs = list_partner_reservations(partner=partner)[:200]
        payload = [_serialize_reservation(sbi) for sbi in qs]
        return Response({"data": ReservationCardSerializer(payload, many=True).data})


class PartnerReservationDetailView(APIView):
    permission_classes = [IsPartnerOwner]

    def get(self, request, ref: str):
        partner = _partner_of(request)
        try:
            sbi = StayBookingItem.objects.select_related(
                "order_item__order", "property", "room_type", "rate_plan"
            ).get(order_item__order__ref=ref, property__partner=partner)
        except StayBookingItem.DoesNotExist:
            return _error(
                "NOT_FOUND",
                f"No reservation with ref '{ref}'.",
                status.HTTP_404_NOT_FOUND,
            )
        return Response({"data": _serialize_reservation(sbi)})


def _serialize_reservation(sbi: StayBookingItem) -> dict:
    nights = (sbi.checkout_date - sbi.checkin_date).days
    return {
        "order_ref": sbi.order_item.order.ref,
        "item_status": sbi.order_item.status,
        "checkin": sbi.checkin_date,
        "checkout": sbi.checkout_date,
        "nights": nights,
        "property_name": sbi.property.name,
        "property_slug": sbi.property.slug,
        "room_type_name": sbi.room_type.name,
        "rate_plan_name": sbi.rate_plan.name,
        "guest_email": sbi.order_item.order.guest_email,
        "guest_phone": sbi.order_item.order.guest_phone,
        "adults": sbi.guests_adults,
        "children": sbi.guests_children,
        "total_minor": sbi.order_item.total_minor,
        "currency": sbi.order_item.currency,
        "created_at": sbi.order_item.order.created_at,
    }


def _partner_of(request):
    return (
        request.user.partner_memberships.filter(
            role="owner",
            revoked_at__isnull=True,
        )
        .first()
        .partner
    )


def _error(code, message, http_status) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": {}}},
        status=http_status,
    )
