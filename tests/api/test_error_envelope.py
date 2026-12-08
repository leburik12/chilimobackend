"""
Every error, from every layer, must be shaped as:

    {"error": {"code": "...", "message": "...", "fields": {...}}}

This test proves it by hitting endpoints with bad input and verifying the
shape. If DRF leaks its native error shape anywhere, this fails.
"""
from __future__ import annotations

import uuid

import pytest
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def _db_access(request):
    """Every test in this file may touch the ORM."""
    if "no_db" not in request.keywords:
        request.getfixturevalue("db")


def assert_envelope(resp):
    """Every error response must have the envelope shape."""
    assert "error" in resp.json(), f"Missing 'error' key in {resp.json()}"
    err = resp.json()["error"]
    assert "code" in err, f"Missing 'code' in {err}"
    assert "message" in err, f"Missing 'message' in {err}"
    assert "fields" in err, f"Missing 'fields' in {err}"
    assert isinstance(err["code"], str)
    assert isinstance(err["message"], str)
    assert isinstance(err["fields"], dict)


def test_search_missing_dates():
    resp = APIClient().get("/api/v1/stays/search?anchor_lat=9&anchor_lng=38")
    assert resp.status_code == 400
    assert_envelope(resp)


def test_search_invalid_date():
    resp = APIClient().get(
        "/api/v1/stays/search?anchor_lat=9&anchor_lng=38"
        "&checkin=not-a-date&checkout=2027-01-17",
    )
    assert resp.status_code == 400
    assert_envelope(resp)


def test_search_missing_anchor():
    resp = APIClient().get(
        "/api/v1/stays/search?checkin=2027-01-15&checkout=2027-01-17",
    )
    assert resp.status_code == 400
    assert_envelope(resp)


def test_detail_not_found():
    resp = APIClient().get("/api/v1/stays/no-such-property")
    assert resp.status_code == 404
    assert_envelope(resp)


def test_cms_page_not_found():
    resp = APIClient().get("/api/v1/cms/pages/no-such-page")
    assert resp.status_code == 404
    assert_envelope(resp)


def test_booking_invalid_json():
    resp = APIClient().post(
        "/api/v1/stays/no-such/book",
        {}, format="json",
    )
    assert resp.status_code in (404, 400, 422)
    assert_envelope(resp)


def test_login_missing_credentials():
    resp = APIClient().post("/api/v1/auth/login", {}, format="json")
    assert resp.status_code == 400
    assert_envelope(resp)


def test_login_wrong_password():
    resp = APIClient().post(
        "/api/v1/auth/login",
        {"email": "nobody@example.com", "password": "wrong"},
        format="json",
    )
    assert resp.status_code == 401
    assert_envelope(resp)


def test_refresh_missing_token():
    resp = APIClient().post("/api/v1/auth/refresh", {}, format="json")
    assert resp.status_code == 400
    assert_envelope(resp)


def test_refresh_invalid_token():
    resp = APIClient().post(
        "/api/v1/auth/refresh", {"refresh": "garbage"}, format="json",
    )
    assert resp.status_code == 401
    assert_envelope(resp)


def test_partner_no_auth():
    resp = APIClient().get("/api/v1/partner/properties")
    assert resp.status_code == 401
    assert_envelope(resp)


def test_partner_bad_token():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
    resp = client.get("/api/v1/partner/properties")
    assert resp.status_code == 401
    assert_envelope(resp)


def test_partner_no_permission():
    """A signed-in non-partner cannot access partner endpoints."""
    from apps.accounts.models import User
    from apps.accounts.services.sessions import issue_tokens
    user = User.objects.create_user(
        email=f"c-{uuid.uuid4().hex[:6]}@ex.com", password="pw",
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
    resp = client.get("/api/v1/partner/properties")
    assert resp.status_code == 403
    assert_envelope(resp)


def test_admin_no_auth():
    resp = APIClient().get("/api/v1/admin/approvals")
    assert resp.status_code == 401
    assert_envelope(resp)


def test_admin_wrong_role():
    """A staff member without review roles is rejected with 403."""
    from apps.accounts.models import StaffProfile, User
    from apps.accounts.services.sessions import issue_tokens
    user = User.objects.create_user(
        email=f"bm-{uuid.uuid4().hex[:6]}@ex.com", password="pw", is_staff=True,
    )
    StaffProfile.objects.create(user=user, role="BM")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {issue_tokens(user)['access']}")
    resp = client.get("/api/v1/admin/approvals")
    assert resp.status_code == 403
    assert_envelope(resp)


def test_method_not_allowed():
    resp = APIClient().delete("/api/v1/stays/search")
    assert resp.status_code == 405
    assert_envelope(resp)


def test_unknown_endpoint():
    resp = APIClient().get("/api/v1/does/not/exist")
    assert resp.status_code == 404
    assert_envelope(resp)


def test_confirm_missing_input():
    resp = APIClient().post("/api/v1/payments/confirm", {}, format="json")
    assert resp.status_code == 400
    assert_envelope(resp)
