"""Catalog — Attraction, Tour, TourDay, TourDeparture."""
from django.contrib.gis.db import models as gis_models
from django.db import models

from core.models.base import (
    AuditModel,
    LocatableModel,
    SoftDeleteModel,
    TimeStampedModel,
    UUIDModel,
    VersionedModel,
)


class Attraction(
    UUIDModel, TimeStampedModel, SoftDeleteModel, AuditModel,
    VersionedModel, LocatableModel,
):
    STATUS_CHOICES = [("draft", "Draft"), ("published", "Published"),
                      ("archived", "Archived")]

    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=200)
    name_am = models.CharField(max_length=200, blank=True, default="")
    destination = models.ForeignKey(
        "geo.Destination", on_delete=models.PROTECT, related_name="attractions",
    )
    category = models.ForeignKey(
        "taxonomy.TaxonomyTerm", on_delete=models.PROTECT, related_name="+",
    )
    description = models.TextField(blank=True, default="")
    highlights = models.JSONField(default=list)
    opening_hours = models.CharField(max_length=240, blank=True, default="")
    meeting_point = models.CharField(max_length=240, blank=True, default="")
    typical_duration_min = models.PositiveIntegerField(null=True, blank=True)
    price_minor = models.BigIntegerField(default=0)
    currency = models.CharField(max_length=3, default="USD")
    bookable = models.BooleanField(default=False)
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    rating_count = models.PositiveIntegerField(default=0)
    cover_media = models.ForeignKey(
        "media.MediaAsset", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="draft", db_index=True,
    )

    class Meta:
        db_table = "catalog_attraction"


class AttractionTag(models.Model):
    attraction = models.ForeignKey(
        Attraction, on_delete=models.CASCADE, related_name="tags",
    )
    term = models.ForeignKey("taxonomy.TaxonomyTerm", on_delete=models.PROTECT)

    class Meta:
        db_table = "catalog_attraction_tag"
        unique_together = [("attraction", "term")]


class Tour(UUIDModel, TimeStampedModel, SoftDeleteModel, AuditModel, VersionedModel):
    STATUS_CHOICES = [("draft", "Draft"), ("published", "Published"),
                      ("archived", "Archived")]
    DIFFICULTY_CHOICES = [("easy", "Easy"), ("moderate", "Moderate"),
                          ("challenging", "Challenging")]

    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=200)
    summary = models.CharField(max_length=400, blank=True, default="")
    badge = models.CharField(max_length=32, blank=True, default="")
    difficulty = models.CharField(
        max_length=16, choices=DIFFICULTY_CHOICES, blank=True, default="",
    )
    days = models.PositiveSmallIntegerField()
    price_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3, default="USD")
    max_group_size = models.PositiveSmallIntegerField(null=True, blank=True)
    per_departure_capacity = models.PositiveSmallIntegerField(null=True, blank=True)
    inclusions = models.JSONField(default=list)
    exclusions = models.JSONField(default=list)
    cover_media = models.ForeignKey(
        "media.MediaAsset", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    route_path = gis_models.LineStringField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="draft", db_index=True,
    )

    class Meta:
        db_table = "catalog_tour"
        constraints = [
            models.CheckConstraint(check=models.Q(days__gt=0), name="tour_days_positive"),
            models.CheckConstraint(
                check=models.Q(price_minor__gte=0), name="tour_price_non_negative",
            ),
        ]


class TourDestination(models.Model):
    tour = models.ForeignKey(Tour, on_delete=models.CASCADE, related_name="stops")
    destination = models.ForeignKey("geo.Destination", on_delete=models.PROTECT)
    sort_order = models.PositiveSmallIntegerField()

    class Meta:
        db_table = "catalog_tour_destination"
        unique_together = [("tour", "destination")]
        ordering = ["sort_order"]


class TourDay(UUIDModel):
    tour = models.ForeignKey(
        Tour, on_delete=models.CASCADE, related_name="itinerary",
    )
    day_number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=200)
    location = models.CharField(max_length=200, blank=True, default="")
    detail_html = models.TextField(blank=True, default="")
    stay_text = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "catalog_tour_day"
        unique_together = [("tour", "day_number")]
        ordering = ["day_number"]


class TourDeparture(UUIDModel):
    STATUS_CHOICES = [("scheduled", "Scheduled"), ("cancelled", "Cancelled"),
                      ("completed", "Completed")]
    tour = models.ForeignKey(
        Tour, on_delete=models.CASCADE, related_name="departures",
    )
    depart_date = models.DateField()
    return_date = models.DateField()
    capacity = models.PositiveSmallIntegerField()
    seats_booked = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="scheduled",
    )

    class Meta:
        db_table = "catalog_tour_departure"
        unique_together = [("tour", "depart_date")]
        constraints = [
            models.CheckConstraint(
                check=models.Q(return_date__gte=models.F("depart_date")),
                name="dep_return_after_depart",
            ),
            models.CheckConstraint(
                check=models.Q(seats_booked__lte=models.F("capacity")),
                name="dep_seats_le_capacity",
            ),
        ]
        indexes = [
            models.Index(fields=["depart_date", "status"], name="dep_date_status_idx"),
        ]