"""
Payment persistence. Two models:

    PaymentIntent  — one per checkout attempt for one order. Tracks the
                     provider, the tx_ref, and the status.
    Transaction    — an append-only log of money movement (charge, refund,
                     payout, adjustment, chargeback). One intent can have
                     multiple transactions (e.g. one charge + one refund).

Reference: Architecture doc §6.2 (Booking group), DOC-009 §11.3.
"""

from __future__ import annotations

from django.db import models

from core.models.base import TimeStampedModel, UUIDModel


class PaymentIntent(UUIDModel, TimeStampedModel):
    """
    A single checkout attempt. Multiple intents per order are allowed —
    a user can retry after abandoning the Chapa page.
    """

    PROVIDER_CHOICES = [
        ("chapa", "Chapa"),
        ("telebirr", "Telebirr"),
        ("stripe", "Stripe"),
        ("bank_transfer", "Bank transfer"),
        ("null", "Null (dev/test)"),
        ("cash", "Cash"),
    ]
    STATUS_CHOICES = [
        ("created", "Created"),
        ("processing", "Processing"),
        ("requires_action", "Requires action"),
        ("succeeded", "Succeeded"),
        ("failed", "Failed"),
        ("cancelled", "Cancelled"),
        ("refunded", "Refunded"),
        ("partially_refunded", "Partially refunded"),
    ]

    order = models.ForeignKey(
        "bookings.Order",
        on_delete=models.CASCADE,
        related_name="payment_intents",
    )
    provider = models.CharField(max_length=16, choices=PROVIDER_CHOICES)
    provider_ref = models.CharField(max_length=120, blank=True, default="")
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="created",
        db_index=True,
    )
    idempotency_key = models.CharField(max_length=120, unique=True)
    raw_response = models.JSONField(null=True, blank=True)

    class Meta:
        db_table = "payments_intent"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["order", "status"], name="intent_order_status_idx"),
            models.Index(
                fields=["provider", "provider_ref"], name="intent_provider_ref_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.idempotency_key} ({self.status})"


class Transaction(UUIDModel):
    """
    Append-only money-movement log. Each row is one event: a charge that
    succeeded, a refund, a chargeback, etc.

    Never updated after creation. `parent_txn_id` links a refund to its
    original charge.
    """

    KIND_CHOICES = [
        ("charge", "Charge"),
        ("refund", "Refund"),
        ("payout", "Payout"),
        ("adjustment", "Adjustment"),
        ("chargeback", "Chargeback"),
    ]
    PROVIDER_CHOICES = PaymentIntent.PROVIDER_CHOICES

    intent = models.ForeignKey(
        PaymentIntent,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transactions",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, db_index=True)
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    provider = models.CharField(max_length=16, choices=PROVIDER_CHOICES)
    provider_txn_id = models.CharField(max_length=120, blank=True, default="")
    parent_txn = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="children",
    )
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = "payments_transaction"
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(
                fields=["intent", "occurred_at"], name="txn_intent_occurred_idx"
            ),
            models.Index(fields=["kind", "occurred_at"], name="txn_kind_occurred_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.kind}:{self.amount_minor} {self.currency}"
