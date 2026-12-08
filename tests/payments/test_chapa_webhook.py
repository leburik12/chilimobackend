"""
Proves the Chapa webhook:
  - Rejects requests with invalid signatures
  - Accepts valid x-chapa-signature
  - Accepts valid chapa-signature
  - Is idempotent (same event delivered twice)
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.bookings.models import Order
from tests.payments.test_confirm_flow import property_with_room  # noqa: F401


SECRET = "test-webhook-secret"


def _sign_body(body: bytes) -> str:
    return hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def _sign_secret() -> str:
    return hmac.new(SECRET.encode(), SECRET.encode(), hashlib.sha256).hexdigest()


@pytest.mark.django_db(transaction=True)
@override_settings(CHAPA_WEBHOOK_SECRET=SECRET, PAYMENT_PROVIDER="null")
def test_webhook_rejects_bad_signature():
    client = APIClient()
    resp = client.post(
        "/api/v1/payments/chapa/webhook",
        data=b'{"event":"charge.success","tx_ref":"chilimo-2026-123456-abc"}',
        content_type="application/json",
        HTTP_X_CHAPA_SIGNATURE="wrong",
    )
    assert resp.status_code == 401


@pytest.mark.django_db(transaction=True)
@override_settings(CHAPA_WEBHOOK_SECRET=SECRET, PAYMENT_PROVIDER="null")
def test_webhook_accepts_x_chapa_signature(property_with_room):  # noqa: F811
    prop, rt, plan, checkin = property_with_room
    client = APIClient()

    resp = client.post(f"/api/v1/stays/{prop.slug}/book", {
        "room_type_id": str(rt.id), "rate_plan_id": str(plan.id),
        "checkin": checkin.isoformat(),
        "checkout": (checkin + timedelta(days=2)).isoformat(),
        "adults": 2, "children": 0,
        "guest_email": "g@ex.com", "lead_guest_name": "G",
    }, format="json")
    order_ref = resp.json()["data"]["order_ref"]

    tx_ref = f"chilimo-{order_ref.replace('CH-','')}-abc123"
    body = json.dumps({
        "event": "charge.success", "tx_ref": tx_ref, "status": "success",
    }).encode()
    sig = _sign_body(body)

    resp = client.post(
        "/api/v1/payments/chapa/webhook",
        data=body, content_type="application/json",
        HTTP_X_CHAPA_SIGNATURE=sig,
    )
    assert resp.status_code == 200
    assert Order.objects.get(ref=order_ref).status == "confirmed"


@pytest.mark.django_db(transaction=True)
@override_settings(CHAPA_WEBHOOK_SECRET=SECRET, PAYMENT_PROVIDER="null")
def test_webhook_accepts_chapa_signature(property_with_room):  # noqa: F811
    prop, rt, plan, checkin = property_with_room
    client = APIClient()

    resp = client.post(f"/api/v1/stays/{prop.slug}/book", {
        "room_type_id": str(rt.id), "rate_plan_id": str(plan.id),
        "checkin": checkin.isoformat(),
        "checkout": (checkin + timedelta(days=2)).isoformat(),
        "adults": 2, "children": 0,
        "guest_email": "g@ex.com", "lead_guest_name": "G",
    }, format="json")
    order_ref = resp.json()["data"]["order_ref"]

    tx_ref = f"chilimo-{order_ref.replace('CH-','')}-xyz"
    body = json.dumps({"event": "charge.success", "tx_ref": tx_ref}).encode()
    sig = _sign_secret()

    resp = client.post(
        "/api/v1/payments/chapa/webhook",
        data=body, content_type="application/json",
        HTTP_CHAPA_SIGNATURE=sig,
    )
    assert resp.status_code == 200
    assert Order.objects.get(ref=order_ref).status == "confirmed"


@pytest.mark.django_db(transaction=True)
@override_settings(CHAPA_WEBHOOK_SECRET=SECRET, PAYMENT_PROVIDER="null")
def test_webhook_is_idempotent(property_with_room):  # noqa: F811
    prop, rt, plan, checkin = property_with_room
    client = APIClient()

    resp = client.post(f"/api/v1/stays/{prop.slug}/book", {
        "room_type_id": str(rt.id), "rate_plan_id": str(plan.id),
        "checkin": checkin.isoformat(),
        "checkout": (checkin + timedelta(days=2)).isoformat(),
        "adults": 2, "children": 0,
        "guest_email": "g@ex.com", "lead_guest_name": "G",
    }, format="json")
    order_ref = resp.json()["data"]["order_ref"]

    tx_ref = f"chilimo-{order_ref.replace('CH-','')}-idem"
    body = json.dumps({"event": "charge.success", "tx_ref": tx_ref}).encode()
    sig = _sign_body(body)

    for _ in range(3):
        r = client.post(
            "/api/v1/payments/chapa/webhook",
            data=body, content_type="application/json",
            HTTP_X_CHAPA_SIGNATURE=sig,
        )
        assert r.status_code == 200

    assert Order.objects.get(ref=order_ref).status == "confirmed"
