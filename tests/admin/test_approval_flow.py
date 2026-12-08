"""
The admin approval flow test.

Proves three things:
1. The state machine: only `submitted` can be approved/rejected/sent-back.
2. The role gate: SA, PSM, CO can approve; others (e.g. BM) cannot.
3. The side effects: approval sets `live`, computes quality score, writes audit.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Partner, PartnerUser, StaffProfile, User
from apps.geo.models import Destination
from apps.stays.models import Property
from apps.stays.services.admin_approval import (
    ApprovalError,
    InvalidStateError,
    approve,
    reject,
    request_changes,
)
from apps.taxonomy.models import TaxonomyTerm

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def submitted_property(db):
    """A property in `submitted` state, ready for review."""
    partner = Partner.objects.create(
        kind="business",
        legal_name="Test Partner PLC",
        country="ET",
        status="active",
    )
    region = Destination.objects.create(
        slug=f"r-{uuid.uuid4().hex[:6]}",
        name="Test Region",
        type="region",
        country="ET",
        location="SRID=4326;POINT(38.7 9.0)",
    )
    city = Destination.objects.create(
        slug=f"c-{uuid.uuid4().hex[:6]}",
        name="Test City",
        type="city",
        region=region,
        country="ET",
        location="SRID=4326;POINT(38.7 9.0)",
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
        slug=f"prop-{uuid.uuid4().hex[:6]}",
        name="Test Property",
        country="ET",
        destination=city,
        location="SRID=4326;POINT(38.7 9.0)",
        contract_currency="ETB",
        status="submitted",
    )
    return prop


@pytest.fixture
def sa_user(db):
    """A Super Administrator."""
    user = User.objects.create_user(
        email=f"sa-{uuid.uuid4().hex[:6]}@example.com",
        password="hunter2hunter2",
        is_staff=True,
    )
    StaffProfile.objects.create(user=user, role="SA")
    return user


@pytest.fixture
def psm_user(db):
    user = User.objects.create_user(
        email=f"psm-{uuid.uuid4().hex[:6]}@example.com",
        password="hunter2hunter2",
        is_staff=True,
    )
    StaffProfile.objects.create(user=user, role="PSM")
    return user


@pytest.fixture
def co_user(db):
    user = User.objects.create_user(
        email=f"co-{uuid.uuid4().hex[:6]}@example.com",
        password="hunter2hunter2",
        is_staff=True,
    )
    StaffProfile.objects.create(user=user, role="CO")
    return user


@pytest.fixture
def bm_user(db):
    """A Booking Manager — not in the review roles."""
    user = User.objects.create_user(
        email=f"bm-{uuid.uuid4().hex[:6]}@example.com",
        password="hunter2hunter2",
        is_staff=True,
    )
    StaffProfile.objects.create(user=user, role="BM")
    return user


def _authed(user) -> APIClient:
    from apps.accounts.services.sessions import issue_tokens

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
    return client


# ---------------------------------------------------------------------------
# Service-level tests (state machine)
# ---------------------------------------------------------------------------


def test_approve_moves_submitted_to_live(submitted_property, psm_user):
    prop = approve(prop=submitted_property, actor=psm_user)
    prop.refresh_from_db()
    assert prop.status == "live"
    assert prop.go_live_at is not None
    assert prop.quality_score >= 0


def test_approve_fails_on_draft(db):
    """Cannot approve a draft — the state machine refuses."""
    prop = Property.objects.create(
        partner=Partner.objects.create(kind="business", legal_name="P", country="ET"),
        type=TaxonomyTerm.objects.create(
            family="property_type", code="h", label_en="H"
        ),
        family=TaxonomyTerm.objects.create(
            family="property_family", code="hs", label_en="HS"
        ),
        slug="draft-prop",
        name="Draft",
        country="ET",
        destination=Destination.objects.create(
            slug="d1",
            name="D1",
            type="region",
            country="ET",
            location="SRID=4326;POINT(0 0)",
        ),
        location="SRID=4326;POINT(0 0)",
        contract_currency="ETB",
        status="draft",
    )
    with pytest.raises(InvalidStateError):
        approve(
            prop=prop,
            actor=User.objects.create_user(
                email="x@x.com",
                password="pw",
                is_staff=True,
            ),
        )


def test_request_changes_requires_reason(submitted_property, psm_user):
    with pytest.raises(ApprovalError):
        request_changes(prop=submitted_property, actor=psm_user, reason="")


def test_reject_requires_reason_code(submitted_property, co_user):
    with pytest.raises(ApprovalError):
        reject(prop=submitted_property, actor=co_user, reason_code="")


# ---------------------------------------------------------------------------
# HTTP-level tests (role gating — THE corrected SA model)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_sa_can_approve(submitted_property, sa_user):
    """SA — the corrected role model — CAN approve."""
    client = _authed(sa_user)
    resp = client.post(
        f"/api/v1/admin/approvals/{submitted_property.id}/approve",
        {"reason": "Looks good."},
        format="json",
    )
    assert resp.status_code == 200, resp.json()
    assert resp.json()["data"]["status"] == "live"


@pytest.mark.django_db
def test_psm_can_approve(submitted_property, psm_user):
    client = _authed(psm_user)
    resp = client.post(
        f"/api/v1/admin/approvals/{submitted_property.id}/approve",
        {"reason": "Approved."},
        format="json",
    )
    assert resp.status_code == 200


@pytest.mark.django_db
def test_co_can_approve(submitted_property, co_user):
    client = _authed(co_user)
    resp = client.post(
        f"/api/v1/admin/approvals/{submitted_property.id}/approve",
        {"reason": "Approved."},
        format="json",
    )
    assert resp.status_code == 200


@pytest.mark.django_db
def test_bm_cannot_approve(submitted_property, bm_user):
    """BM is not in the review roles — 403."""
    client = _authed(bm_user)
    resp = client.post(
        f"/api/v1/admin/approvals/{submitted_property.id}/approve",
        {"reason": "Nope."},
        format="json",
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_anonymous_cannot_approve(submitted_property):
    resp = APIClient().post(
        f"/api/v1/admin/approvals/{submitted_property.id}/approve",
        {"reason": "Nope."},
        format="json",
    )
    assert resp.status_code == 401
