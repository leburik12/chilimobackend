"""
Property detail selector — the read-side query for one property.

Returns the full property: content (per locale), amenities, photos, rooms
with rate plans and prices for the requested dates, policies, and nearby
Chilimo attractions/events.

The detail selector is intentionally separate from the search selector
because detail returns ~40 fields per property while search returns ~12.
"""

from __future__ import annotations

from datetime import date

from django.contrib.gis.geos import Point

from apps.geo.models import Landmark
from apps.stays.models import (
    Property,
    PropertyPhoto,
    RateNight,
    RoomType,
)
from core.pricing.engine import (
    PriceBreakdown,
    PricingError,
    RateNightInput,
    compute_stay_price,
)
from core.utils.time import each_night


def get_property_detail(*, slug: str, locale: str = "en"):
    """
    Return the property and everything needed to render the detail page,
    or raise Property.DoesNotExist.

    The view catches DoesNotExist and returns 404.
    """
    prop = (
        Property.objects.alive()
        .select_related("partner", "destination", "type", "family")
        .prefetch_related(
            "content",
            "amenities__term",
            "fees",
            "contacts",
            "photos__media",
            "photos__category",
            "room_types__rate_plans__cancellation_policy",
            "room_types__amenities__term",
            "room_types__bed_configs",
        )
        .get(slug=slug, status="live")
    )
    return prop


def get_room_rates(
    *,
    prop: Property,
    checkin: date,
    checkout: date,
    adults: int,
    children: int,
) -> list[dict]:
    """
    For each room type, return its rate plans with a computed price for
    the requested dates. Rooms with no available rate for the dates are
    excluded (they don't appear in the "Rooms and rates" block).
    """
    nights = list(each_night(checkin, checkout))
    results: list[dict] = []

    for room_type in prop.room_types.all():
        if room_type.deleted_at is not None:
            continue
        if room_type.status != "open":
            continue
        if room_type.max_occupancy < (adults + children):
            continue

        plans = []
        for plan in room_type.rate_plans.all():
            if plan.deleted_at is not None or plan.closed:
                continue
            rate_nights = list(
                RateNight.objects.filter(
                    rate_plan=plan, night_date__in=nights
                ).order_by("night_date")
            )
            if len(rate_nights) != len(nights):
                continue
            rn_inputs = [
                RateNightInput(
                    night_date=r.night_date,
                    price_1_minor=r.price_1_minor,
                    price_2_minor=r.price_2_minor,
                    price_3_minor=r.price_3_minor,
                    price_4_minor=r.price_4_minor,
                    currency=r.currency,
                    min_stay=r.min_stay,
                    max_stay=r.max_stay,
                    closed=r.closed,
                )
                for r in rate_nights
            ]
            try:
                breakdown = compute_stay_price(
                    checkin=checkin,
                    checkout=checkout,
                    adults=adults,
                    children=children,
                    rate_nights=rn_inputs,
                    currency=prop.contract_currency,
                )
            except PricingError:
                continue

            # Remaining units on the first night (the binding constraint)
            inv = (
                room_type.inventory.filter(night_date__in=nights)
                .order_by("night_date")
                .first()
            )
            remaining = 0
            if inv:
                remaining = inv.units_total - inv.units_sold - inv.units_held

            plans.append(
                {
                    "id": plan.id,
                    "name": plan.name,
                    "meal_plan": plan.meal_plan,
                    "payment_model": plan.payment_model,
                    "cancellation": _policy_dict(plan),
                    "price": breakdown.to_snapshot(),
                    "remaining_units": remaining if remaining <= 5 else None,
                }
            )

        if not plans:
            continue

        results.append(
            {
                "id": room_type.id,
                "name": room_type.name,
                "max_adults": room_type.max_adults,
                "max_children": room_type.max_children,
                "max_occupancy": room_type.max_occupancy,
                "size_sqm": room_type.size_sqm,
                "bathroom_type": room_type.bathroom_type,
                "amenities": [
                    {"code": a.term.code, "label": a.term.label_en}
                    for a in room_type.amenities.all()
                ],
                "bed_configs": [
                    {"option_name": c.option_name, "beds": c.beds}
                    for c in room_type.bed_configs.all()
                ],
                "photos": [
                    {
                        "storage_key": p.media.storage_key,
                        "storage_bucket": p.media.storage_bucket,
                        "category": p.category.code,
                    }
                    for p in room_type.photos.all()
                ],
                "rate_plans": plans,
            }
        )

    return results


def get_nearby_landmarks(prop: Property, limit: int = 5) -> list[dict]:
    """
    Top N nearest landmarks by distance from the property.

    Uses `Distance()` as a queryset annotation rather than `.distance()` as
    a manager method. This works with any manager (plain `Manager`,
    `SoftDeleteManager`, `GeoManager`) because it is a database-level
    annotation, and it uses the GiST index on `Landmark.location`.

    `Landmark.location` is `geography`, so `lm.distance.m` is already meters.
    """
    from django.contrib.gis.db.models.functions import Distance

    qs = (
        Landmark.objects.filter(is_active=True)
        .annotate(distance=Distance("location", prop.location))
        .order_by("distance")[:limit]
    )
    return [
        {
            "type": lm.type,
            "name": lm.name,
            "distance_m": int(lm.distance.m),
        }
        for lm in qs
    ]


def _policy_dict(plan) -> dict:
    """Serialise the rate plan's cancellation policy into a JSON-safe shape."""
    policy = plan.cancellation_policy
    return {
        "name": policy.name,
        "is_refundable": policy.is_refundable,
        "no_show_charge": policy.no_show_charge,
        "tiers": policy.tiers,
    }
