"""RoomType, RoomBedConfiguration, RoomAmenity."""
from django.db import models

from core.models.base import SoftDeleteModel, TimeStampedModel, UUIDModel, VersionedModel


class RoomType(UUIDModel, TimeStampedModel, SoftDeleteModel, VersionedModel):
    BATHROOM_CHOICES = [
        ("private", "Private"),
        ("shared", "Shared"),
        ("ensuite", "Ensuite"),
    ]
    STATUS_CHOICES = [("open", "Open"), ("closed", "Closed"), ("archived", "Archived")]

    property = models.ForeignKey(
        "stays.Property", on_delete=models.CASCADE, related_name="room_types",
    )
    internal_code = models.CharField(max_length=40)
    name = models.CharField(max_length=160)
    name_am = models.CharField(max_length=160, blank=True, default="")
    max_adults = models.PositiveSmallIntegerField()
    max_children = models.PositiveSmallIntegerField(default=0)
    max_occupancy = models.PositiveSmallIntegerField()
    size_sqm = models.PositiveIntegerField(null=True, blank=True)
    floor_range = models.CharField(max_length=32, blank=True, default="")
    view = models.ForeignKey(
        "taxonomy.TaxonomyTerm", null=True, blank=True,
        on_delete=models.PROTECT, related_name="+",
    )
    units = models.PositiveIntegerField()
    bathroom_type = models.CharField(
        max_length=16, choices=BATHROOM_CHOICES, default="private",
    )
    accessibility = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="open")

    class Meta:
        db_table = "stays_room_type"
        unique_together = [("property", "internal_code")]
        constraints = [
            models.CheckConstraint(
                check=models.Q(max_occupancy__gte=models.F("max_adults")),
                name="room_occupancy_gte_adults",
            ),
            models.CheckConstraint(check=models.Q(units__gt=0), name="room_units_gt_zero"),
        ]


class RoomBedConfiguration(UUIDModel):
    room_type = models.ForeignKey(
        RoomType, on_delete=models.CASCADE, related_name="bed_configs",
    )
    option_name = models.CharField(max_length=80)
    beds = models.JSONField()

    class Meta:
        db_table = "stays_room_bed_config"


class RoomAmenity(models.Model):
    room_type = models.ForeignKey(
        RoomType, on_delete=models.CASCADE, related_name="amenities",
    )
    term = models.ForeignKey("taxonomy.TaxonomyTerm", on_delete=models.PROTECT)

    class Meta:
        db_table = "stays_room_amenity"
        unique_together = [("room_type", "term")]