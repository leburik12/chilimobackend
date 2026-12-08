"""The unified order model. See DOC-009 §2.1 — one cart, per-item cancellation."""
from django.db import models

from core.models.base import (
    AuditModel,
    SoftDeleteModel,
    TimeStampedModel,
    UUIDModel,
    VersionedModel,
)


class Order(UUIDModel, TimeStampedModel, SoftDeleteModel, AuditModel, VersionedModel):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("partially_cancelled", "Partially cancelled"),
        ("cancelled", "Cancelled"),
        ("completed", "Completed"),
        ("refunded", "Refunded"),
    ]

    ref = models.CharField(max_length=24, unique=True)
    user = models.ForeignKey(
        "accounts.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="orders",
    )
    guest_email = models.EmailField()
    guest_phone = models.CharField(max_length=32, blank=True, default="")
    status = models.CharField(
        max_length=24, choices=STATUS_CHOICES, default="draft", db_index=True,
    )
    country = models.CharField(max_length=2)
    currency = models.CharField(max_length=3)
    subtotal_minor = models.BigIntegerField(default=0)
    taxes_minor = models.BigIntegerField(default=0)
    fees_minor = models.BigIntegerField(default=0)
    discount_minor = models.BigIntegerField(default=0)
    total_minor = models.BigIntegerField(default=0)
    promo_code = models.CharField(max_length=40, blank=True, default="")
    expires_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    hold_ids = models.JSONField(
        default=list,
        help_text="UUIDs of StayHold rows reserved at booking time. "
                  "Consumed (released as sold) when the payment confirms.",
    )

    class Meta:
        db_table = "bookings_order"
        indexes = [
            models.Index(fields=["user", "status"], name="order_user_status_idx"),
            models.Index(fields=["status", "created_at"], name="order_status_created_idx"),
            models.Index(fields=["guest_email"], name="order_email_idx"),
        ]


class OrderItem(UUIDModel, TimeStampedModel):
    KIND_CHOICES = [
        ("tour", "Tour"),
        ("stay", "Stay"),
        ("event_ticket", "Event ticket"),
        ("attraction", "Attraction"),
        ("bundle", "Bundle"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("cancelled", "Cancelled"),
        ("no_show", "No show"),
        ("checked_out", "Checked out"),
        ("refunded", "Refunded"),
    ]

    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="items",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="pending",
    )
    reference_id = models.UUIDField()
    quote_snapshot = models.JSONField()
    policy_snapshot = models.JSONField()
    total_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    refund_minor = models.BigIntegerField(default=0)

    class Meta:
        db_table = "bookings_order_item"
        indexes = [
            models.Index(fields=["kind", "reference_id"], name="item_kind_ref_idx"),
        ]


class StayBookingItem(models.Model):
    """Extension table — the stay-specific fields for an order item."""

    order_item = models.OneToOneField(
        OrderItem, on_delete=models.CASCADE,
        primary_key=True, related_name="stay_details",
    )
    property = models.ForeignKey(
        "stays.Property", on_delete=models.PROTECT, related_name="bookings",
    )
    room_type = models.ForeignKey("stays.RoomType", on_delete=models.PROTECT)
    rate_plan = models.ForeignKey("stays.RatePlan", on_delete=models.PROTECT)
    checkin_date = models.DateField()
    checkout_date = models.DateField()
    guests_adults = models.PositiveSmallIntegerField()
    guests_children = models.PositiveSmallIntegerField(default=0)
    property_confirmation_no = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        db_table = "bookings_stay_item"
        constraints = [
            models.CheckConstraint(
                check=models.Q(checkin_date__lt=models.F("checkout_date")),
                name="stay_checkin_before_checkout",
            ),
        ]
        indexes = [
            models.Index(fields=["property", "checkin_date"],
                         name="stay_item_prop_checkin_idx"),
        ]


class OrderTraveler(UUIDModel):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="travelers",
    )
    order_item = models.ForeignKey(
        OrderItem, null=True, blank=True,
        on_delete=models.CASCADE, related_name="travelers",
    )
    full_name = models.CharField(max_length=200)
    date_of_birth = models.DateField(null=True, blank=True)
    nationality = models.CharField(max_length=2, blank=True, default="")
    dietary_notes = models.TextField(blank=True, default="")
    medical_notes = models.TextField(blank=True, default="")
    emergency_name = models.CharField(max_length=200, blank=True, default="")
    emergency_phone = models.CharField(max_length=32, blank=True, default="")
    is_lead = models.BooleanField(default=False)

    class Meta:
        db_table = "bookings_order_traveler"