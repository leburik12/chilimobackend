"""Geography backbone: Destination, Area, Landmark."""

from django.contrib.gis.db import models as gis_models
from django.db import models

from core.models.base import (
    LocatableModel,
    SoftDeleteModel,
    TimeStampedModel,
    UUIDModel,
    VersionedModel,
)


class Destination(
    UUIDModel,
    TimeStampedModel,
    SoftDeleteModel,
    VersionedModel,
    LocatableModel,
):
    TYPE_CHOICES = [("city", "City"), ("region", "Region")]
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("published", "Published"),
        ("archived", "Archived"),
    ]

    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=160)
    name_am = models.CharField(max_length=160, blank=True, default="")
    type = models.CharField(max_length=8, choices=TYPE_CHOICES)
    region = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="cities",
    )
    country = models.CharField(max_length=2, db_index=True)
    boundary = gis_models.MultiPolygonField(null=True, blank=True)
    altitude_m = models.IntegerField(null=True, blank=True)
    tagline = models.CharField(max_length=200, blank=True, default="")
    long_description = models.TextField(blank=True, default="")
    highlights = models.JSONField(default=list)
    best_time_to_visit = models.CharField(max_length=120, blank=True, default="")
    primary_category = models.CharField(max_length=32, blank=True, default="")
    unesco = models.BooleanField(default=False)
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    rating_count = models.PositiveIntegerField(default=0)
    cover_media = models.ForeignKey(
        "media.MediaAsset",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="draft",
        db_index=True,
    )

    class Meta:
        db_table = "geo_destination"
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(type="region", region__isnull=True)
                    | models.Q(type="city", region__isnull=False)
                ),
                name="destination_type_region_consistent",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Area(UUIDModel, TimeStampedModel):
    destination = models.ForeignKey(
        Destination,
        on_delete=models.PROTECT,
        related_name="areas",
    )
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120)
    geom = gis_models.MultiPolygonField(srid=4326)

    class Meta:
        db_table = "geo_area"
        unique_together = [("destination", "slug")]


class Landmark(UUIDModel, TimeStampedModel, LocatableModel):
    TYPE_CHOICES = [
        ("airport", "Airport"),
        ("bus_station", "Bus station"),
        ("city_centre", "City centre"),
        ("hospital", "Hospital"),
        ("beach", "Beach"),
        ("market", "Market"),
        ("other", "Other"),
    ]

    destination = models.ForeignKey(
        Destination,
        on_delete=models.PROTECT,
        related_name="landmarks",
    )
    type = models.CharField(max_length=16, choices=TYPE_CHOICES)
    name = models.CharField(max_length=160)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "geo_landmark"
