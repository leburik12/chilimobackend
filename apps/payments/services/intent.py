"""
Payment intent service. Creates a Chapa (or null-provider) payment intent,
gets a checkout URL, and returns it to the caller.

The `tx_ref` embeds the order ref so the webhook can extract it later:

    order_ref = CH-2026-123456
    tx_ref    = chilimo-2026-123456-a1b2c3

Reference: Chapa API docs — Accept Payment.
"""

from __future__ import annotations

import uuid

from django.conf import settings

from apps.bookings.models import Order
from apps.payments.models import PaymentIntent
from apps.payments.providers import get_provider
from apps.payments.providers.base import PaymentProviderError


class PaymentIntentError(Exception):
    """Base for intent failures."""


def create_intent(
    *,
    order: Order,
    callback_url: str,
    return_url: str,
    customer_email: str,
    first_name: str,
    last_name: str,
    phone_number: str = "",
    title: str = "Chilimo booking",
    description: str = "",
) -> dict:
    """
    Create a payment intent for `order` via the configured provider.

    Returns:
        {
            "checkout_url": "...",
            "tx_ref": "...",
            "provider": "chapa",
            "intent_id": "<uuid>",
        }

    Raises PaymentIntentError on any provider failure.
    """
    if order.status != "pending":
        raise PaymentIntentError(
            f"Order {order.ref} is in status '{order.status}', not 'pending'."
        )
    if order.total_minor <= 0:
        raise PaymentIntentError(f"Order {order.ref} has no total to charge.")

    # Build a tx_ref that embeds the order ref for webhook extraction.
    # CH-2026-123456 → chilimo-2026-123456-<6hex>
    order_ref_core = order.ref.replace("CH-", "")  # '2026-123456'
    tx_ref = f"chilimo-{order_ref_core}-{uuid.uuid4().hex[:6]}"

    # Reuse an existing pending intent if one already exists for this order
    # (e.g. the user closed the checkout page and retried).
    existing = (
        PaymentIntent.objects.filter(
            order=order,
            status__in=("created", "requires_action"),
        )
        .order_by("-created_at")
        .first()
    )

    provider = get_provider()

    try:
        initialized = provider.initialize(
            amount_minor=order.total_minor,
            currency=order.currency,
            email=customer_email,
            first_name=first_name or "Chilimo",
            last_name=last_name or "Guest",
            phone_number=phone_number,
            tx_ref=tx_ref,
            callback_url=callback_url,
            return_url=return_url,
            title=title,
            description=description or f"Booking {order.ref}",
            meta={"order_ref": order.ref},
        )
    except PaymentProviderError as e:
        raise PaymentIntentError(f"Provider failed: {e}") from e

    if existing is not None:
        # Update the existing intent with the new tx_ref
        existing.provider = provider.name
        existing.provider_ref = initialized.provider_ref
        existing.amount_minor = order.total_minor
        existing.currency = order.currency
        existing.status = "created"
        existing.idempotency_key = tx_ref
        existing.raw_response = {"checkout_url": initialized.checkout_url}
        existing.save()
        intent = existing
    else:
        intent = PaymentIntent.objects.create(
            order=order,
            provider=provider.name,
            provider_ref=initialized.provider_ref,
            amount_minor=order.total_minor,
            currency=order.currency,
            status="created",
            idempotency_key=tx_ref,
            raw_response={"checkout_url": initialized.checkout_url},
        )

    return {
        "checkout_url": initialized.checkout_url,
        "tx_ref": initialized.tx_ref,
        "provider": provider.name,
        "intent_id": str(intent.id),
    }
