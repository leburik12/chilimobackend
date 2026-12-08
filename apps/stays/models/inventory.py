"""InventoryNight, RateNight, StayHold.

The CHECK constraint `inv_never_negative` is the database-level enforcement
of "never oversell". Even if application code is buggy, Postgres refuses
the write. This is the schema-as-source-of-truth principle (ADR-0003).
"""
from django.db import models

from core.models.base import UUIDModel


class InventoryNight(UUIDModel):
    room_type = models.ForeignKey(
        "stays.RoomType", on_delete=models.CASCADE, related_name="inventory",
    )
    night_date = models.DateField(db_index=True)
    units_total = models.IntegerField()
    units_sold = models.IntegerField(default=0)
    units_held = models.IntegerField(default=0)
    closed = models.BooleanField(default=False)

    class Meta:
        db_table = "stays_inventory_night"
        unique_together = [("room_type", "night_date")]
        constraints = [
            models.CheckConstraint(
                check=models.Q(
                    units_total__gte=models.F("units_sold") + models.F("units_held"),
                ),
                name="inv_never_negative",
            ),
            models.CheckConstraint(
                check=models.Q(units_sold__gte=0, units_held__gte=0, units_total__gte=0),
                name="inv_non_negative",
            ),
        ]


class RateNight(UUIDModel):
    rate_plan = models.ForeignKey(
        "stays.RatePlan", on_delete=models.CASCADE, related_name="rates",
    )
    night_date = models.DateField(db_index=True)
    price_1_minor = models.BigIntegerField()
    price_2_minor = models.BigIntegerField(null=True, blank=True)
    price_3_minor = models.BigIntegerField(null=True, blank=True)
    price_4_minor = models.BigIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=3)
    min_stay = models.PositiveSmallIntegerField(default=1)
    max_stay = models.PositiveSmallIntegerField(null=True, blank=True)
    closed_to_arrival = models.BooleanField(default=False)
    closed_to_departure = models.BooleanField(default=False)
    closed = models.BooleanField(default=False)

    class Meta:
        db_table = "stays_rate_night"
        unique_together = [("rate_plan", "night_date")]
        constraints = [
            models.CheckConstraint(
                check=models.Q(price_1_minor__gte=0),
                name="rate_price_non_negative",
            ),
        ]


class StayHold(UUIDModel):
    session_id = models.UUIDField(db_index=True)
    property = models.ForeignKey("stays.Property", on_delete=models.CASCADE)
    room_type = models.ForeignKey("stays.RoomType", on_delete=models.CASCADE)
    night_date = models.DateField(db_index=True)
    quantity = models.PositiveIntegerField()
    expires_at = models.DateTimeField(db_index=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "stays_hold"
        constraints = [
            models.CheckConstraint(check=models.Q(quantity__gt=0), name="hold_qty_positive"),
        ]
        indexes = [
            models.Index(
                fields=["expires_at"],
                name="hold_expiry_idx",
                condition=models.Q(released_at__isnull=True),
            ),
            models.Index(
                fields=["room_type", "night_date"],
                name="hold_rt_date_idx",
                condition=models.Q(released_at__isnull=True),
            ),
        ]