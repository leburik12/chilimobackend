"""
Booking service — orchestrates hold + order creation.

This is the only place that composes:
    reserve_hold() from inventory.py
    compute_stay_price() from pricing/engine.py
    Order / OrderItem / StayBookingItem creation

Every Reserve button in the frontend hits this.
"""

from __future__ import annotations

import uuid
from datetime import date
from random import randint

from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Order, OrderItem, StayBookingItem
from apps.stays.models import Property, RateNight, RatePlan, RoomType
from apps.stays.services.inventory import reserve_hold
from core.pricing.engine import (
    PriceBreakdown,
    PricingError,
    RateNightInput,
    compute_stay_price,
)
from core.utils.time import each_night


class BookingError(Exception):
    """Base for booking failures."""


class BookingConflictError(BookingError):
    """Inventory is insufficient for the requested dates."""


def create_stay_booking(
    *,
    property_slug: str,
    room_type_id: uuid.UUID,
    rate_plan_id: uuid.UUID,
    checkin: date,
    checkout: date,
    adults: int,
    children: int,
    guest_email: str,
    guest_phone: str,
    lead_guest_name: str,
) -> dict:
    """
    Create a stay booking. Returns the order ref, hold ids, expiry, and
    the price breakdown.

    The holds are short-lived (15 min). Payment confirmation calls
    confirm_hold() with these hold ids.

    Raises BookingError on invalid input, BookingConflictError if the
    inventory is insufficient.
    """
    # ---- 1. Load and validate the property graph ----
    try:
        prop = Property.objects.alive().get(slug=property_slug, status="live")
    except Property.DoesNotExist:
        raise BookingError(f"Property '{property_slug}' not found or not live.")

    try:
        room_type = RoomType.objects.alive().get(
            id=room_type_id,
            property=prop,
            status="open",
        )
    except RoomType.DoesNotExist:
        raise BookingError(f"Room type {room_type_id} not found for this property.")

    try:
        plan = RatePlan.objects.alive().get(
            id=rate_plan_id,
            room_type=room_type,
            closed=False,
        )
    except RatePlan.DoesNotExist:
        raise BookingError(f"Rate plan {rate_plan_id} not found for this room type.")

    if room_type.max_occupancy < (adults + children):
        raise BookingError(
            f"Room type {room_type.internal_code} allows at most "
            f"{room_type.max_occupancy} guests."
        )

    # ---- 2. Compute the price from live ARI ----
    nights = list(each_night(checkin, checkout))
    rate_nights = list(
        RateNight.objects.filter(rate_plan=plan, night_date__in=nights).order_by(
            "night_date"
        )
    )
    if len(rate_nights) != len(nights):
        raise BookingConflictError(
            "No rate available for some of the requested nights."
        )

    breakdown = compute_stay_price(
        checkin=checkin,
        checkout=checkout,
        adults=adults,
        children=children,
        rate_nights=[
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
        ],
        currency=prop.contract_currency,
    )

    # ---- 3. Reserve inventory (atomic, raises ConflictError on oversell) ----
    session_id = uuid.uuid4()
    try:
        holds = reserve_hold(
            session_id=session_id,
            room_type_id=room_type.id,
            nights=nights,
            quantity=1,
        )
    except Exception as e:
        raise BookingConflictError(str(e))

    # ---- 4. Create the order + item ----
    with transaction.atomic():
        order_ref = _generate_order_ref()
        order = Order.objects.create(
            ref=order_ref,
            guest_email=guest_email,
            guest_phone=guest_phone,
            status="pending",
            country=prop.country,
            currency=prop.contract_currency,
            subtotal_minor=breakdown.subtotal_minor,
            taxes_minor=breakdown.taxes_minor,
            fees_minor=breakdown.fees_minor,
            discount_minor=breakdown.discount_minor,
            total_minor=breakdown.total_minor,
            expires_at=holds[0].expires_at if holds else timezone.now(),
            hold_ids=[str(h.id) for h in holds],
        )
        item = OrderItem.objects.create(
            order=order,
            kind="stay",
            status="pending",
            reference_id=prop.id,
            quote_snapshot=breakdown.to_snapshot(),
            policy_snapshot={
                "cancellation": {
                    "name": plan.cancellation_policy.name,
                    "is_refundable": plan.cancellation_policy.is_refundable,
                    "no_show_charge": plan.cancellation_policy.no_show_charge,
                    "tiers": plan.cancellation_policy.tiers,
                },
                "payment_model": plan.payment_model,
            },
            total_minor=breakdown.total_minor,
            currency=prop.contract_currency,
        )
        StayBookingItem.objects.create(
            order_item=item,
            property=prop,
            room_type=room_type,
            rate_plan=plan,
            checkin_date=checkin,
            checkout_date=checkout,
            guests_adults=adults,
            guests_children=children,
        )

    return {
        "order_ref": order_ref,
        "hold_ids": [str(h.id) for h in holds],
        "expires_at": holds[0].expires_at if holds else None,
        "total_minor": breakdown.total_minor,
        "currency": breakdown.currency,
        "checkin": checkin,
        "checkout": checkout,
        "breakdown": breakdown.to_snapshot(),
    }


def _generate_order_ref() -> str:
    """Human-readable order reference: CH-YYYY-NNNNNN."""
    return f"CH-{timezone.now().year}-{randint(100_000, 999_999):06d}"
