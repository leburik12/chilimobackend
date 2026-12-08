"""
Partner ARI calendar endpoints. All require IsPartnerOwner.

GET  /api/v1/partner/properties/{slug}/calendar?from=&to=    — bulk read
POST /api/v1/partner/properties/{slug}/calendar/bulk         — bulk edit
"""

from datetime import date, timedelta

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers.partner.calendar import (
    BulkCalendarEditSerializer,
    CalendarReadSerializer,
)
from apps.stays.models import InventoryNight, RateNight, RoomType
from apps.stays.selectors.partner_listing import get_partner_property
from core.permissions.partner import IsPartnerOwner


class PartnerCalendarReadView(APIView):
    permission_classes = [IsPartnerOwner]

    def get(self, request, slug: str):
        partner = _partner_of(request)
        try:
            prop = get_partner_property(partner=partner, slug=slug)
        except Exception:
            return _error(
                "NOT_FOUND", f"No property '{slug}'.", status.HTTP_404_NOT_FOUND
            )

        try:
            date_from = date.fromisoformat(request.query_params["from"])
            date_to = date.fromisoformat(request.query_params["to"])
        except (KeyError, ValueError):
            return _error(
                "INVALID_DATES",
                "from and to are required (ISO dates).",
                status.HTTP_400_BAD_REQUEST,
            )
        if date_from > date_to:
            return _error(
                "INVALID_DATES", "from must be <= to.", status.HTTP_400_BAD_REQUEST
            )
        if (date_to - date_from).days > 92:
            return _error(
                "RANGE_TOO_LARGE",
                "Range must be <= 92 days.",
                status.HTTP_400_BAD_REQUEST,
            )

        rooms = []
        for room_type in prop.room_types.alive():
            if room_type.deleted_at is not None or room_type.status == "archived":
                continue
            inv_qs = InventoryNight.objects.filter(
                room_type=room_type,
                night_date__range=(date_from, date_to),
            ).order_by("night_date")
            inv_data = [
                {
                    "night_date": r.night_date,
                    "units_total": r.units_total,
                    "units_sold": r.units_sold,
                    "units_held": r.units_held,
                    "closed": r.closed,
                }
                for r in inv_qs
            ]

            for plan in room_type.rate_plans.alive():
                if plan.deleted_at is not None:
                    continue
                rate_qs = RateNight.objects.filter(
                    rate_plan=plan,
                    night_date__range=(date_from, date_to),
                ).order_by("night_date")
                rate_data = [
                    {
                        "night_date": r.night_date,
                        "price_1_minor": r.price_1_minor,
                        "price_2_minor": r.price_2_minor,
                        "price_3_minor": r.price_3_minor,
                        "price_4_minor": r.price_4_minor,
                        "currency": r.currency,
                        "min_stay": r.min_stay,
                        "max_stay": r.max_stay,
                        "closed_to_arrival": r.closed_to_arrival,
                        "closed_to_departure": r.closed_to_departure,
                        "closed": r.closed,
                    }
                    for r in rate_qs
                ]
                rooms.append(
                    {
                        "room_type_id": room_type.id,
                        "room_type_name": room_type.name,
                        "rate_plan_id": plan.id,
                        "rate_plan_name": plan.name,
                        "inventory": inv_data,
                        "rates": rate_data,
                    }
                )

        return Response({"data": CalendarReadSerializer(rooms, many=True).data})


class PartnerCalendarBulkEditView(APIView):
    permission_classes = [IsPartnerOwner]

    def post(self, request, slug: str):
        partner = _partner_of(request)
        try:
            prop = get_partner_property(partner=partner, slug=slug)
        except Exception:
            return _error(
                "NOT_FOUND", f"No property '{slug}'.", status.HTTP_404_NOT_FOUND
            )

        ser = BulkCalendarEditSerializer(data=request.data)
        if not ser.is_valid():
            return _error(
                "VALIDATION_ERROR",
                "Invalid bulk edit.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                fields=ser.errors,
            )

        d = ser.validated_data
        room_type = RoomType.objects.alive().get(id=d["room_type_id"], property=prop)

        # Expand the date range into concrete dates honoring days_of_week
        days = _expand_dates(d["date_from"], d["date_to"], d.get("days_of_week") or [])

        # Apply to every date
        updated = 0
        for night_date in days:
            inv, _ = InventoryNight.objects.get_or_create(
                room_type=room_type,
                night_date=night_date,
                defaults={
                    "units_total": room_type.units,
                    "units_sold": 0,
                    "units_held": 0,
                },
            )
            if "units_total" in d:
                inv.units_total = d["units_total"]
            if "closed" in d:
                inv.closed = d["closed"]
            inv.save()
            updated += 1

            if d.get("rate_plan_id"):
                rate, _ = RateNight.objects.get_or_create(
                    rate_plan_id=d["rate_plan_id"],
                    night_date=night_date,
                    defaults={"price_1_minor": 0, "currency": prop.contract_currency},
                )
                for field in ("price_1_minor", "price_2_minor", "min_stay", "closed"):
                    if field in d:
                        setattr(rate, field, d[field])
                rate.save()

        return Response({"data": {"updated_days": updated}})


def _expand_dates(
    date_from: date, date_to: date, days_of_week: list[int]
) -> list[date]:
    """Yield every date in [date_from, date_to] whose weekday is in days_of_week
    (0=Monday ... 6=Sunday). Empty list = all days."""
    result = []
    current = date_from
    while current <= date_to:
        if not days_of_week or current.weekday() in days_of_week:
            result.append(current)
        current += timedelta(days=1)
    return result


def _partner_of(request):
    return (
        request.user.partner_memberships.filter(
            role="owner",
            revoked_at__isnull=True,
        )
        .first()
        .partner
    )


def _error(code, message, http_status, fields=None) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": fields or {}}},
        status=http_status,
    )
