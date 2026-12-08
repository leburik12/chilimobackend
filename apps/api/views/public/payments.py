"""
Payment endpoints.

POST /api/v1/payments/confirm
    Body: {order_ref, tx_ref}
    Verify the payment with the provider, confirm the order.

GET /api/v1/payments/chapa/callback
    Chapa's redirect target. Verifies on the server, then confirms.

POST /api/v1/payments/chapa/webhook
    Chapa's server-to-server event. Verifies signature, confirms idempotently.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments.services.confirm import (
    ConfirmationError,
    confirm_stay_payment,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# POST /api/v1/payments/confirm
# ---------------------------------------------------------------------------


class ConfirmPaymentView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        order_ref = (request.data.get("order_ref") or "").strip()
        tx_ref = (request.data.get("tx_ref") or "").strip()
        if not order_ref or not tx_ref:
            return _error(
                "MISSING_INPUT",
                "order_ref and tx_ref are required.",
                status.HTTP_400_BAD_REQUEST,
            )
        try:
            order = confirm_stay_payment(order_ref=order_ref, provider_tx_ref=tx_ref)
        except ConfirmationError as e:
            return _error("CONFIRMATION_FAILED", str(e), status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "data": {
                    "order_ref": order.ref,
                    "status": order.status,
                    "confirmed_at": order.confirmed_at,
                }
            }
        )


# ---------------------------------------------------------------------------
# GET /api/v1/payments/chapa/callback
# ---------------------------------------------------------------------------


class ChapaCallbackView(APIView):
    """
    Chapa's `callback_url`. Chapa sends status, ref_id, trx_ref as query
    params. We verify server-side and confirm.

    Also accepts the return_url path. Handles both for robustness.
    """

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        tx_ref = (
            request.query_params.get("tx_ref")
            or request.query_params.get("trx_ref")
            or ""
        ).strip()
        if not tx_ref:
            return _error(
                "MISSING_TX_REF", "tx_ref is required.", status.HTTP_400_BAD_REQUEST
            )
        try:
            order = confirm_stay_payment(
                order_ref=_order_ref_from_tx(tx_ref),
                provider_tx_ref=tx_ref,
            )
        except ConfirmationError as e:
            return _error("CONFIRMATION_FAILED", str(e), status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "data": {
                    "order_ref": order.ref,
                    "status": order.status,
                }
            }
        )


# ---------------------------------------------------------------------------
# POST /api/v1/payments/chapa/webhook
# ---------------------------------------------------------------------------


class ChapaWebhookView(APIView):
    """
    Chapa's server-to-server webhook. Verifies the request signature, then
    confirms the payment idempotently.

    Reference: Chapa API docs — Webhooks.

    Environment:
        CHAPA_WEBHOOK_SECRET — the "Secret hash" from the Chapa dashboard.
    """

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        raw_body = request.body
        signature_ok = _verify_signature(
            raw_body=raw_body,
            headers=request.headers,
            secret=getattr(settings, "CHAPA_WEBHOOK_SECRET", ""),
        )
        if not signature_ok:
            logger.warning("Chapa webhook: invalid signature")
            return HttpResponse(status=status.HTTP_401_UNAUTHORIZED)

        try:
            event = json.loads(raw_body.decode())
        except json.JSONDecodeError:
            logger.warning("Chapa webhook: invalid JSON")
            return HttpResponse(status=status.HTTP_400_BAD_REQUEST)

        event_type = event.get("event", "")
        tx_ref = event.get("tx_ref") or event.get("trx_ref")

        if event_type != "charge.success" or not tx_ref:
            logger.info("Chapa webhook: event=%s, ignored", event_type)
            return HttpResponse(status=status.HTTP_200_OK)

        order_ref = _order_ref_from_tx(tx_ref)
        try:
            order = confirm_stay_payment(order_ref=order_ref, provider_tx_ref=tx_ref)
        except ConfirmationError as e:
            logger.warning(
                "Chapa webhook: confirmation failed for %s: %s", order_ref, e
            )
            # Return 200 so Chapa doesn't retry into a loop. The confirmation
            # error is ours, not theirs — we'll reconcile out-of-band.
            return HttpResponse(status=status.HTTP_200_OK)

        logger.info("Chapa webhook: order %s confirmed", order.ref)
        return HttpResponse(status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _verify_signature(*, raw_body: bytes, headers, secret: str) -> bool:
    """
    Accept if EITHER `chapa-signature` OR `x-chapa-signature` matches the
    computed HMAC.

    Per Chapa docs:
      - chapa-signature   = HMAC-SHA256(key=secret, msg=secret)
      - x-chapa-signature = HMAC-SHA256(key=secret, msg=raw_body)
    """
    if not secret:
        return False

    def _matches(header_value: str, message: bytes) -> bool:
        expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
        return hmac.compare_digest(header_value, expected)

    chapa_sig = headers.get("chapa-signature", "")
    x_chapa_sig = headers.get("x-chapa-signature", "")

    if chapa_sig and _matches(chapa_sig, secret.encode()):
        return True
    if x_chapa_sig and _matches(x_chapa_sig, raw_body):
        return True
    return False


def _order_ref_from_tx(tx_ref: str) -> str:
    """
    Extract order ref from tx_ref.

    tx_ref format: `chilimo-{year}-{sequence}-{random}`
    e.g.          `chilimo-2026-123456-a1b2c3`
    order ref:    `CH-2026-123456`
    """
    if tx_ref.startswith("chilimo-"):
        parts = tx_ref.split("-")
        # chilimo-2026-123456-a1b2c3 → parts = ['chilimo','2026','123456','a1b2c3']
        if len(parts) >= 4:
            return f"CH-{parts[1]}-{parts[2]}"
    return tx_ref


def _error(code: str, message: str, http_status: int) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": {}}},
        status=http_status,
    )
