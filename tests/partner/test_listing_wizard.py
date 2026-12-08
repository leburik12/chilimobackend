"""Proves the partner can create, edit, and submit a listing via HTTP."""

from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Partner, PartnerUser, StaffProfile, User
from apps.geo.models import Destination
from apps.stays.models import Property, RoomType
from apps.taxonomy.models import TaxonomyTerm


@pytest.fixture
def partner_user(db):
    user = User.objects.create_user(
        email=f"p-{uuid.uuid4().hex[:6]}@ex.com",
        password="pw",
        is_partner_owner=True,
    )
    partner = Partner.objects.create(
        legal_name="Test Partner",
        kind="business",
        country="ET",
        status="active",
    )
    PartnerUser.objects.create(partner=partner, user=user, role="owner")
    return user, partner


@pytest.fixture
def seed_taxonomy(db):
    from apps.taxonomy.models import TaxonomyTerm

    pt = TaxonomyTerm.objects.create(
        family="property_type", code="hotel", label_en="Hotel"
    )
    pf = TaxonomyTerm.objects.create(family="property_family", code="hs", label_en="HS")
    region = Destination.objects.create(
        slug=f"r-{uuid.uuid4().hex[:6]}",
        name="R",
        type="region",
        country="ET",
        location="SRID=4326;POINT(38.7 9.0)",
    )
    city = Destination.objects.create(
        slug=f"c-{uuid.uuid4().hex[:6]}",
        name="C",
        type="city",
        region=region,
        country="ET",
        location="SRID=4326;POINT(38.7 9.0)",
    )
    return pt, pf, city


def _authed(user):
    from apps.accounts.services.sessions import issue_tokens

    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
    return c


@pytest.mark.django_db
def test_partner_full_wizard(partner_user, seed_taxonomy):
    user, partner = partner_user
    pt, pf, city = seed_taxonomy
    client = _authed(user)

    # 1. Create draft
    resp = client.post(
        "/api/v1/partner/properties",
        {
            "name": "E2E Hotel",
            "type_id": str(pt.id),
            "family_id": str(pf.id),
            "country": "ET",
            "destination_id": str(city.id),
            "location_lat": 9.0192,
            "location_lng": 38.7578,
        },
        format="json",
    )
    assert resp.status_code == 201, resp.json()
    slug = resp.json()["data"]["slug"]
    assert Property.objects.get(slug=slug).status == "draft"

    # 2. Update draft
    resp = client.patch(
        f"/api/v1/partner/properties/{slug}",
        {
            "star_rating": 4,
            "star_source": "self",
        },
        format="json",
    )
    assert resp.status_code == 200

    # 3. Add content
    resp = client.put(
        f"/api/v1/partner/properties/{slug}/content",
        {
            "locale": "en",
            "summary": "A test property.",
            "description": "Really a test.",
            "neighbourhood": "",
        },
        format="json",
    )
    assert resp.status_code == 200

    # 4. Add a room type directly (the wizard would call a dedicated endpoint)
    prop = Property.objects.get(slug=slug)
    RoomType.objects.create(
        property=prop,
        internal_code="STD",
        name="Standard",
        max_adults=2,
        max_occupancy=3,
        units=5,
    )

    # 5. Submit
    resp = client.post(f"/api/v1/partner/properties/{slug}/submit", format="json")
    assert resp.status_code == 200, resp.json()
    assert resp.json()["data"]["status"] == "submitted"

    # 6. Partner appears in the admin queue
    admin = User.objects.create_user(
        email=f"admin-{uuid.uuid4().hex[:6]}@ex.com",
        password="pw",
        is_staff=True,
    )
    StaffProfile.objects.create(user=admin, role="PSM")
    admin_client = _authed(admin)
    resp = admin_client.get("/api/v1/admin/approvals")
    assert resp.status_code == 200
    slugs = [c["slug"] for c in resp.json()["data"]]
    assert slug in slugs
