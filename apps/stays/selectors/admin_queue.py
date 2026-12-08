"""Read-side queries for the admin approval queue."""

from __future__ import annotations

from django.db.models import QuerySet

from apps.stays.models import Property


def list_submitted(*, country: str | None = None) -> QuerySet:
    """Submitted properties waiting for review, oldest first (FIFO)."""
    qs = (
        Property.objects.alive()
        .filter(status="submitted")
        .select_related("partner", "destination", "type", "family")
        .order_by("updated_at")
    )
    if country:
        qs = qs.filter(country=country)
    return qs


def get_submitted(*, property_id) -> Property:
    """One submitted property by id. Raises DoesNotExist if not submitted."""
    return (
        Property.objects.alive()
        .select_related("partner", "destination", "type", "family")
        .prefetch_related("content", "photos", "room_types")
        .get(id=property_id, status="submitted")
    )
