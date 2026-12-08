"""RatePlan, CancellationPolicy."""
from django.db import models

from core.models.base import SoftDeleteModel, TimeStampedModel, UUIDModel, VersionedModel


class CancellationPolicy(UUIDModel, TimeStampedModel, VersionedModel):
    partner = models.ForeignKey(
        "accounts.Partner", on_delete=models.CASCADE,
        related_name="cancellation_policies",
    )
    name = models.CharField(max_length=120)
    is_refundable = models.BooleanField(default=True)
    no_show_charge = models.CharField(max_length=32, default="first_night")
    tiers = models.JSONField(default=list)

    class Meta:
        db_table = "stays_cancellation_policy"


class RatePlan(UUIDModel, TimeStampedModel, SoftDeleteModel, VersionedModel):
    MEAL_CHOICES = [
        ("room_only", "Room only"),
        ("breakfast", "Breakfast"),
        ("half_board", "Half board"),
        ("full_board", "Full board"),
        ("all_inclusive", "All inclusive"),
    ]
    PAYMENT_CHOICES = [
        ("merchant", "Merchant"),
        ("agency", "Agency"),
        ("deposit", "Deposit"),
    ]

    room_type = models.ForeignKey(
        "stays.RoomType", on_delete=models.CASCADE, related_name="rate_plans",
    )
    name = models.CharField(max_length=160)
    meal_plan = models.CharField(
        max_length=16, choices=MEAL_CHOICES, default="room_only",
    )
    cancellation_policy = models.ForeignKey(
        CancellationPolicy, on_delete=models.PROTECT,
    )
    payment_model = models.CharField(
        max_length=16, choices=PAYMENT_CHOICES, default="merchant",
    )
    parent_plan = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    derivation_rule = models.JSONField(null=True, blank=True)
    currency = models.CharField(max_length=3)
    audience = models.CharField(max_length=32, default="public")
    restrictions = models.JSONField(default=dict)
    closed = models.BooleanField(default=False)

    class Meta:
        db_table = "stays_rate_plan"