"""
Partner listing service — create, update, submit a property.

The wizard calls these in sequence. Every field is persisted on each PATCH,
so the partner can close the browser and resume from the server.
"""

from __future__ import annotations

import uuid

from django.db import transaction
from django.utils import timezone

from apps.stays.models import Property, PropertyContent, PropertyPolicy


class ListingError(Exception):
    pass


class ListingStateError(ListingError):
    pass


def create_draft(
    *, partner, name: str, type_id, family_id, country: str, destination_id, location
) -> Property:
    """Create an empty draft property for the partner to fill in."""
    slug = _generate_slug(name)
    prop = Property.objects.create(
        partner=partner,
        type_id=type_id,
        family_id=family_id,
        slug=slug,
        name=name,
        country=country,
        destination_id=destination_id,
        location=location,
        contract_currency="ETB",
        status="draft",
    )
    PropertyPolicy.objects.create(property=prop)
    return prop


def update_draft(*, prop: Property, data: dict) -> Property:
    """Apply partial updates to a draft property. Only draft state is writable."""
    if prop.status != "draft":
        raise ListingStateError(
            f"Property is in state '{prop.status}'. Only drafts can be edited."
        )
    for field, value in data.items():
        if field in {"locale", "summary", "description", "neighbourhood"}:
            continue  # content is written separately
        if hasattr(prop, field):
            setattr(prop, field, value)
    prop.save()
    return prop


def update_content(
    *,
    prop: Property,
    locale: str,
    summary: str = "",
    description: str = "",
    neighbourhood: str = "",
) -> None:
    """Upsert the localized content for a property."""
    PropertyContent.objects.update_or_create(
        property=prop,
        locale=locale,
        defaults={
            "summary": summary,
            "description": description,
            "neighbourhood": neighbourhood,
        },
    )


def submit_for_review(*, prop: Property) -> Property:
    """Transition draft -> submitted. Requires at least one room type."""
    if prop.status != "draft":
        raise ListingStateError(
            f"Only drafts can be submitted. Current: {prop.status}."
        )
    if not prop.room_types.exists():
        raise ListingError("Add at least one room type before submitting.")
    prop.status = "submitted"
    prop.save(update_fields=["status", "updated_at"])
    return prop


def _generate_slug(name: str) -> str:
    """Slug from name, plus a short suffix to avoid collisions."""
    import re

    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "property"
    return f"{base[:80]}-{uuid.uuid4().hex[:6]}"
