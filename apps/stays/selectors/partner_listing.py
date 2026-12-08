"""Read-side queries for the partner hub."""

from __future__ import annotations

from django.db.models import Prefetch, QuerySet

from apps.stays.models import Property, RoomType


def list_partner_properties(*, partner) -> QuerySet:
    """All properties belonging to the partner, all states."""
    return (
        Property.objects.alive()
        .filter(partner=partner)
        .select_related("destination", "type", "family")
        .order_by("-updated_at")
    )


def get_partner_property(*, partner, slug: str) -> Property:
    """One property, scoped to the partner. Raises DoesNotExist."""
    return (
        Property.objects.alive()
        .filter(partner=partner, slug=slug)
        .select_related("destination", "type", "family")
        .prefetch_related("content", "room_types__rate_plans")
        .get()
    )


def list_partner_reservations(*, partner) -> QuerySet:
    """
    All stay order items for the partner's properties, newest first.
    Returns stay_items (StayBookingItem) with the parent order.
    """
    from apps.bookings.models import StayBookingItem

    return (
        StayBookingItem.objects.filter(property__partner=partner)
        .select_related("order_item__order", "property", "room_type", "rate_plan")
        .order_by("-order_item__order__created_at")
    )
