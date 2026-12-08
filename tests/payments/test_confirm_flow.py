"""
End-to-end test: book → confirm → inventory is sold, order is confirmed,
email is queued.

Uses the null provider so it never hits Chapa. The null provider always
returns status="success", so the confirmation flow completes instantly.
"""
from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings.models import Order
from apps.notifications.models import Notification
from apps.stays.models import InventoryNight, StayHold


@pytest.fixture
def property_with_room(db):
    """A live property with a room, a rate plan, and 2 nights of inventory."""
    from apps.accounts.models import Partner
    from apps.geo.models import Destination
    from apps.stays.models import (
        CancellationPolicy, InventoryNight, Property, RateNight, RatePlan, RoomType,
    )
    from apps.taxonomy.models import TaxonomyTerm

    partner = Partner.objects.create(
        kind="business", legal_name="P PLC", country="ET", status="active",
    )
    region = Destination.objects.create(
        slug=f"r-{uuid.uuid4().hex[:6]}", name="R", type="region",
        country="ET", location="SRID=4326;POINT(38.7 9.0)",
    )
    city = Destination.objects.create(
        slug=f"c-{uuid.uuid4().hex[:6]}", name="C", type="city",
        region=region, country="ET", location="SRID=4326;POINT(38.7 9.0)",
    )
    ptype = TaxonomyTerm.objects.create(
        family="property_type", code="hotel", label_en="Hotel",
    )
    pfamily = TaxonomyTerm.objects.create(
        family="property_family", code="hs", label_en="HS",
    )
    prop = Property.objects.create(
        partner=partner, type=ptype, family=pfamily,
        slug=f"p-{uuid.uuid4().hex[:6]}", name="P",
        country="ET", destination=city,
        location="SRID=4326;POINT(38.7 9.0)",
        contract_currency="ETB", status="live",
    )
    rt = RoomType.objects.create(
        property=prop, internal_code="S", name="Std",
        max_adults=2, max_occupancy=2, units=5,
    )
    cp = CancellationPolicy.objects.create(
        partner=partner, name="Flex", is_refundable=True, tiers=[],
    )
    plan = RatePlan.objects.create(
        room_type=rt, name="Flex", cancellation_policy=cp,
        payment_model="merchant", currency="ETB",
    )
    checkin = timezone.now().date() + timedelta(days=30)
    for i in range(2):
        d = checkin + timedelta(days=i)
        InventoryNight.objects.create(
            room_type=rt, night_date=d,
            units_total=5, units_sold=0, units_held=0,
        )
        RateNight.objects.create(
            rate_plan=plan, night_date=d,
            price_1_minor=90_000, price_2_minor=100_000,
            currency="ETB",
        )
    return prop, rt, plan, checkin


# ─────────────────────────────────────────────────────────────────────────
# THE FIX: tests must run with PAYMENT_PROVIDER="null", not the real one.
# ─────────────────────────────────────────────────────────────────────────

@pytest.mark.django_db(transaction=True)
@override_settings(PAYMENT_PROVIDER="null")
def test_full_booking_to_confirmation(property_with_room):
    prop, rt, plan, checkin = property_with_room
    client = APIClient()

    # 1. Book
    resp = client.post(
        f"/api/v1/stays/{prop.slug}/book",
        {
            "room_type_id": str(rt.id),
            "rate_plan_id": str(plan.id),
            "checkin": checkin.isoformat(),
            "checkout": (checkin + timedelta(days=2)).isoformat(),
            "adults": 2,
            "children": 0,
            "guest_email": "guest@example.com",
            "lead_guest_name": "Guest Name",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.json()
    order_ref = resp.json()["data"]["order_ref"]
    assert Order.objects.get(ref=order_ref).status == "pending"
    assert StayHold.objects.filter(released_at__isnull=True).count() == 2

    # 2. Confirm — null provider always succeeds
    resp = client.post(
        "/api/v1/payments/confirm",
        {"order_ref": order_ref, "tx_ref": f"chilimo-{order_ref.replace('CH-','')}-1"},
        format="json",
    )
    assert resp.status_code == 200, resp.json()
    assert resp.json()["data"]["status"] == "confirmed"

    # 3. Order is confirmed, inventory is sold, email was queued
    order = Order.objects.get(ref=order_ref)
    assert order.status == "confirmed"
    inv = InventoryNight.objects.get(room_type=rt, night_date=checkin)
    assert inv.units_sold == 1
    assert inv.units_held == 0

    notif = Notification.objects.filter(template="booking_confirmed").first()
    assert notif is not None
    assert notif.recipient == "guest@example.com"
    assert notif.status == "sent"


@pytest.mark.django_db(transaction=True)
@override_settings(PAYMENT_PROVIDER="null")
def test_confirm_is_idempotent(property_with_room):
    prop, rt, plan, checkin = property_with_room
    client = APIClient()

    resp = client.post(
        f"/api/v1/stays/{prop.slug}/book",
        {
            "room_type_id": str(rt.id), "rate_plan_id": str(plan.id),
            "checkin": checkin.isoformat(),
            "checkout": (checkin + timedelta(days=2)).isoformat(),
            "adults": 2, "children": 0,
            "guest_email": "guest@example.com", "lead_guest_name": "G",
        }, format="json",
    )
    order_ref = resp.json()["data"]["order_ref"]
    tx_ref = f"chilimo-{order_ref.replace('CH-','')}-1"

    r1 = client.post("/api/v1/payments/confirm",
                     {"order_ref": order_ref, "tx_ref": tx_ref}, format="json")
    r2 = client.post("/api/v1/payments/confirm",
                     {"order_ref": order_ref, "tx_ref": tx_ref}, format="json")
    assert r1.status_code == 200, r1.json()
    assert r2.status_code == 200, r2.json()
    assert r1.json()["data"]["status"] == r2.json()["data"]["status"] == "confirmed"
    # 2 notifications per confirmation: 1 email + 1 SMS.
    # After the second confirm call (idempotent, early return), the count
    # must still be 2 — not 4.
    assert Notification.objects.filter(template="booking_confirmed").count() == 2
