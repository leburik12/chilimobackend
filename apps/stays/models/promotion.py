"""Promotions."""
from django.db import models

from core.models.base import TimeStampedModel, UUIDModel


class Promotion(UUIDModel, TimeStampedModel):
    KIND_CHOICES = [
        ("early_booking", "Early booking"),
        ("last_minute", "Last minute"),
        ("long_stay", "Long stay"),
        ("mobile", "Mobile"),
        ("member", "Member"),
        ("event_week", "Event week"),
    ]

    partner = models.ForeignKey(
        "accounts.Partner", on_delete=models.CASCADE, related_name="promotions",
    )
    property = models.ForeignKey(
        "stays.Property", null=True, blank=True,
        on_delete=models.CASCADE, related_name="promotions",
    )
    kind = models.CharField(max_length=32, choices=KIND_CHOICES)
    discount_pct = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
    )
    discount_minor = models.BigIntegerField(null=True, blank=True)
    booking_from = models.DateTimeField(null=True, blank=True)
    booking_until = models.DateTimeField(null=True, blank=True)
    stay_from = models.DateField(null=True, blank=True)
    stay_until = models.DateField(null=True, blank=True)
    room_type_ids = models.JSONField(default=list)
    rate_plan_ids = models.JSONField(default=list)
    stacking_rule = models.CharField(max_length=16, default="exclusive")
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "stays_promotion"