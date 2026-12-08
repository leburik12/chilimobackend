"""End-to-end test for GET /api/v1/stays/search."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Partner
from apps.geo.models import Destination
from apps.stays.models import (
    CancellationPolicy,
    InventoryNight,
    Property,
    PropertyPhoto,
    RateNight,
    RatePlan,
    RoomType,
)
from apps.media.models import MediaAsset
from apps.taxonomy.models import TaxonomyTerm


@pytest.fixture
def seeded_property(db):
    """
    Create a live property with one room type, one rate plan, and 2 nights
    of inventory + rates around an anchor in Addis Ababa.
    """
    partner = Partner.objects.create(
        kind="business",
        legal_name="Test Hotel PLC",
        country="ET",
    )
    region = Destination.objects.create(
        slug=f"r-{uuid.uuid4().hex[:6]}",
        name="Addis Ababa Region",
        type="region",
        country="ET",
        location="SRID=4326;POINT(38.7578 9.0192)",
    )
    city = Destination.objects.create(
        slug=f"c-{uuid.uuid4().hex[:6]}",
        name="Addis Ababa",
        type="city",
        region=region,
        country="ET",
        location="SRID=4326;POINT(38.7578 9.0192)",
    )
    ptype = TaxonomyTerm.objects.create(
        family="property_type",
        code="hotel",
        label_en="Hotel",
    )
    pfamily = TaxonomyTerm.objects.create(
        family="property_family",
        code="hotel_style",
        label_en="Hotel-style",
    )
    prop = Property.objects.create(
        partner=partner,
        type=ptype,
        family=pfamily,
        slug="test-hotel",
        name="Test Hotel",
        country="ET",
        destination=city,
        location="SRID=4326;POINT(38.7578 9.0192)",
        contract_currency="ETB",
        status="live",
        star_rating=4,
        star_source="official",
    )
    rt = RoomType.objects.create(
        property=prop,
        internal_code="STD",
        name="Standard",
        max_adults=2,
        max_occupancy=3,
        units=5,
    )
    cp = CancellationPolicy.objects.create(
        partner=partner,
        name="Flexible",
        is_refundable=True,
        tiers=[],
    )
    plan = RatePlan.objects.create(
        room_type=rt,
        name="Flexible",
        cancellation_policy=cp,
        payment_model="merchant",
        currency="ETB",
    )
    checkin = timezone.now().date() + timedelta(days=30)
    for i in range(2):
        d = checkin + timedelta(days=i)
        InventoryNight.objects.create(
            room_type=rt,
            night_date=d,
            units_total=5,
            units_sold=0,
            units_held=0,
        )
        RateNight.objects.create(
            rate_plan=plan,
            night_date=d,
            price_1_minor=100_000,
            price_2_minor=120_000,
            currency="ETB",
        )
    return prop, checkin


@pytest.mark.django_db
def test_search_returns_cards_for_live_property(seeded_property):
    prop, checkin = seeded_property
    client = APIClient()

    resp = client.get(
        "/api/v1/stays/search",
        {
            "anchor_lat": 9.0192,
            "anchor_lng": 38.7578,
            "checkin": checkin.isoformat(),
            "checkout": (checkin + timedelta(days=2)).isoformat(),
            "adults": 2,
        },
    )

    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["meta"]["count"] == 1
    assert body["data"][0]["slug"] == "test-hotel"
    # 2 nights × 120,000 = 240,000
    assert body["data"][0]["price"]["total_minor"] == 240_000


@pytest.mark.django_db
def test_search_requires_dates(db):
    client = APIClient()
    resp = client.get(
        "/api/v1/stays/search",
        {
            "anchor_lat": 9.0192,
            "anchor_lng": 38.7578,
        },
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "MISSING_DATES"


@pytest.mark.django_db
def test_search_returns_empty_for_no_match(seeded_property):
    prop, checkin = seeded_property
    client = APIClient()
    resp = client.get(
        "/api/v1/stays/search",
        {
            "anchor_lat": 9.0192,
            "anchor_lng": 38.7578,
            "checkin": checkin.isoformat(),
            "checkout": (checkin + timedelta(days=2)).isoformat(),
            "adults": 2,
            "amenities": "swimming_pool",  # property has none
        },
    )
    assert resp.status_code == 200
    assert resp.json()["meta"]["count"] == 0
