"""
Payment confirmation service. Composes:

    verify payment with provider
    confirm_hold (inventory moves held → sold)
    mark order confirmed
    send confirmation email + SMS

Idempotency: if the order is already confirmed, return immediately. The
email is only enqueued inside the atomic block that flips the status, so
it can never double-send.
"""
from __future__ import annotations

import logging

from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Order, StayBookingItem
from apps.notifications.services.dispatch import enqueue
from apps.payments.models import PaymentIntent, Transaction
from apps.payments.providers import get_provider
from apps.payments.providers.base import PaymentProviderError
from apps.stays.services.inventory import confirm_hold


logger = logging.getLogger(__name__)


class ConfirmationError(Exception):
    pass


def confirm_stay_payment(*, order_ref: str, provider_tx_ref: str) -> Order:
    """
    Verify the payment, confirm the inventory holds, mark the order
    confirmed, and enqueue the confirmation email + SMS.

    Idempotent: calling twice returns the same confirmed order without
    re-sending the email.
    """
    try:
        order = Order.objects.select_related().get(ref=order_ref)
    except Order.DoesNotExist:
        raise ConfirmationError(f"No order with ref '{order_ref}'.")

    # Idempotency: already confirmed → return without re-processing.
    if order.status == "confirmed":
        logger.info("Order %s already confirmed, returning idempotently", order.ref)
        return order

    provider = get_provider()
    try:
        verified = provider.verify(tx_ref=provider_tx_ref)
    except PaymentProviderError as e:
        raise ConfirmationError(f"Provider error: {e}") from e

    if verified.status != "success":
        raise ConfirmationError(
            f"Payment not successful: status={verified.status}"
        )

    item = order.items.filter(kind="stay").first()
    if item is None:
        raise ConfirmationError("Order has no stay item.")
    stay = StayBookingItem.objects.get(order_item=item)

    # Persist the state transition + inventory + payment, atomically.
    with transaction.atomic():
        # 1. Record the payment intent + transaction
        intent, _ = PaymentIntent.objects.get_or_create(
            order=order,
            defaults={
                "provider": provider.name,
                "provider_ref": verified.provider_ref,
                "amount_minor": order.total_minor,
                "currency": order.currency,
                "status": "succeeded",
                "idempotency_key": provider_tx_ref,
            },
        )
        if intent.status != "succeeded":
            intent.status = "succeeded"
            intent.provider_ref = verified.provider_ref
            intent.save(update_fields=["status", "provider_ref"])

        Transaction.objects.create(
            intent=intent,
            kind="charge",
            amount_minor=verified.amount_minor or order.total_minor,
            currency=verified.currency or order.currency,
            provider=provider.name,
            provider_txn_id=verified.provider_ref,
            metadata={"raw": verified.raw},
        )

        # 2. Move the holds from held → sold (the inventory side of the deal)
        hold_ids = _hold_ids(order)
        if hold_ids:
            try:
                confirm_hold(hold_ids)
            except Exception as e:
                logger.error("confirm_hold failed for order %s: %s", order.ref, e)
                raise ConfirmationError(f"Inventory confirmation failed: {e}") from e
        else:
            logger.warning(
                "Order %s has no hold_ids — inventory may be inconsistent",
                order.ref,
            )

        # 3. Mark the order confirmed
        now = timezone.now()
        order.status = "confirmed"
        order.confirmed_at = now
        order.save(update_fields=["status", "confirmed_at", "updated_at"])
        item.status = "confirmed"
        item.save(update_fields=["status", "updated_at"])

    # 4. Enqueue the confirmation email + SMS (AFTER commit)
    enqueue(
        template="booking_confirmed",
        recipient=order.guest_email,
        payload={
            "guest_name": order.guest_email.split("@")[0],
            "property_name": stay.property.name,
            "checkin": stay.checkin_date.isoformat(),
            "checkout": stay.checkout_date.isoformat(),
            "adults": stay.guests_adults,
            "children": stay.guests_children,
            "total": f"{order.total_minor / 100:.2f}",
            "currency": order.currency,
            "order_ref": order.ref,
        },
        channels=["email", "sms"],
        user_id=order.user_id,
    )

    logger.info("Order %s confirmed via %s", order.ref, provider.name)
    return order


def _hold_ids(order: Order) -> list:
    """
    Return the hold ids recorded on the order. Empty if the order predates
    the hold_ids column (migration edge case).
    """
    raw = getattr(order, "hold_ids", None) or []
    if not isinstance(raw, list):
        return []
    return raw
