"""
Search selectors — read-side queries for property cards.

The list endpoint returns cards, not full objects. A card is:
    id, slug, name, cover photo, star rating, destination, distance,
    review score, key amenities, price for the stay, currency.

Cards are built in two steps (Architecture doc §5.6):

1. The database returns candidate properties matching the geo + static filters.
2. The pricing engine computes the price for the requested dates and guests
   for each candidate.

The two-step design keeps the DB query fast and the price accurate.
At launch scale (150 properties) this is a single round-trip per step.
"""
from __future__ import annotations

from datetime import date
from typing import Iterable

from django.contrib.gis.geos import Point
from django.db.models import Prefetch, Q, QuerySet

from apps.stays.models import (
    Property,
    PropertyPhoto,
    RateNight,
    RoomType,
)
from core.geo_services import stays_near_point, stays_in_destination
from core.pricing.engine import (
    PriceBreakdown,
    PricingError,
    RateNightInput,
    compute_stay_price,
)
from core.utils.time import each_night


# ---------------------------------------------------------------------------
# Card shape
# ---------------------------------------------------------------------------

def build_search_cards(
    *,
    anchor: Point | None,
    checkin: date,
    checkout: date,
    adults: int,
    children: int,
    radius_m: int | None = None,
    destination=None,
    filters: dict | None = None,
    limit: int = 100,
) -> list[dict]:
    """
    Build a list of property cards for the search request.

    Parameters
    ----------
    anchor : Point | None
        The geography anchor for "near me" / "near this landmark" searches.
        If None, `destination` must be provided.
    checkin, checkout : date
        The night range [checkin, checkout).
    adults, children : int
        Occupancy for the search.
    radius_m : int | None
        If `anchor` is set, restrict to this radius. Default 5000 m.
    destination : Destination | None
        Filter to a destination. Used if `anchor` is None.
    filters : dict | None
        Additional static filters (amenities, stars, property type).
    limit : int
        Maximum number of cards to return.

    Returns
    -------
    list[dict]
        One dict per available property. Each dict is shaped for the
        ReadSerializer. Properties with no available rate plan for the
        requested dates are excluded.
    """
    # ---- Step 1: candidate properties ----
    qs = _base_property_queryset()

    if anchor is not None:
        qs = stays_near_point(anchor, radius_m or 5000)
    elif destination is not None:
        qs = stays_in_destination(destination)
    else:
        raise ValueError("Either anchor or destination is required.")

    qs = _apply_static_filters(qs, filters or {})
    qs = qs.distinct().prefetch_related(
        Prefetch(
            "photos",
            queryset=PropertyPhoto.objects.filter(is_cover=True).select_related("media"),
            to_attr="cover_photos",
        ),
        Prefetch(
            "room_types",
            queryset=RoomType.objects.alive().prefetch_related("rate_plans"),
            to_attr="active_room_types",
        ),
    )[:limit]

    # ---- Step 2: price each candidate ----
    cards = []
    nights = list(each_night(checkin, checkout))
    for prop in qs:
        breakdown = _best_price_for_property(
            prop=prop,
            nights=nights,
            checkin=checkin,
            checkout=checkout,
            adults=adults,
            children=children,
        )
        if breakdown is None:
            continue
        distance_m = None
        if anchor is not None:
            distance_m = _distance_m(prop, anchor)

        cards.append(_card_dict(
            prop=prop,
            breakdown=breakdown,
            checkin=checkin,
            checkout=checkout,
            distance_m=distance_m,
        ))

    return cards


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _base_property_queryset() -> QuerySet:
    """Live, non-deleted properties with the relations we need for cards."""
    return (
        Property.objects.alive()
        .filter(status="live")
        .select_related("destination", "type", "family")
    )


def _apply_static_filters(qs: QuerySet, filters: dict) -> QuerySet:
    """Apply the filter dict that comes from the querystring."""
    if stars := filters.get("stars_min"):
        qs = qs.filter(star_rating__gte=stars)
    if family_code := filters.get("family"):
        qs = qs.filter(family__code=family_code)
    if country := filters.get("country"):
        qs = qs.filter(country=country)
    if amenity_codes := filters.get("amenities"):
        # Every amenity must be present (AND, not OR)
        for code in amenity_codes:
            qs = qs.filter(amenities__term__code=code)
    if q := filters.get("q"):
        qs = qs.filter(Q(name__icontains=q) | Q(city__icontains=q))
    return qs


def _best_price_for_property(
    *,
    prop: Property,
    nights: list[date],
    checkin: date,
    checkout: date,
    adults: int,
    children: int,
) -> PriceBreakdown | None:
    """
    The lowest price breakdown across all room types × rate plans for this
    property, for the requested occupancy. Returns None if no room type fits.
    """
    best: PriceBreakdown | None = None
    for room_type in getattr(prop, "active_room_types", []):
        if room_type.max_occupancy < (adults + children):
            continue
        for plan in room_type.rate_plans.all():
            if plan.closed:
                continue
            rate_nights = list(
                RateNight.objects
                .filter(rate_plan=plan, night_date__in=nights)
                .order_by("night_date")
            )
            if len(rate_nights) != len(nights):
                continue  # incomplete rate for these dates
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
                b = compute_stay_price(
                    checkin=checkin,
                    checkout=checkout,
                    adults=adults,
                    children=children,
                    rate_nights=rn_inputs,
                    currency=prop.contract_currency,
                )
            except PricingError:
                continue
            if best is None or b.total_minor < best.total_minor:
                best = b
    return best


def _card_dict(
    *,
    prop: Property,
    breakdown: PriceBreakdown,
    checkin: date,
    checkout: date,
    distance_m: int | None,
) -> dict:
    """Shape one property into the dict the serializer expects."""
    covers = getattr(prop, "cover_photos", [])
    cover = covers[0] if covers else None
    return {
        "id": prop.id,
        "slug": prop.slug,
        "name": prop.name,
        "type": prop.type.code if prop.type else None,
        "family": prop.family.code if prop.family else None,
        "star_rating": prop.star_rating,
        "star_source": prop.star_source,
        "destination": {
            "slug": prop.destination.slug,
            "name": prop.destination.name,
            "country": prop.destination.country,
        },
        "cover_photo": {
            "storage_key": cover.media.storage_key if cover else None,
            "storage_bucket": cover.media.storage_bucket if cover else None,
        } if cover else None,
        "quality_score": prop.quality_score,
        "distance_m": distance_m,
        "checkin": checkin.isoformat(),
        "checkout": checkout.isoformat(),
        "price": {
            "currency": breakdown.currency,
            "total_minor": breakdown.total_minor,
            "nights": breakdown.nights,
            "per_night_minor": breakdown.total_minor // max(breakdown.nights, 1),
        },
    }


def _distance_m(prop: Property, anchor: Point) -> int | None:
    """Straight-line distance from the property to the anchor, in meters."""
    return int(prop.location.distance(anchor) * 111_000)  # rough; ST_Distance is exact