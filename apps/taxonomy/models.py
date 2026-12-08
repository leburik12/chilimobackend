"""TaxonomyTerm — every closed set the product manages."""

from django.db import models

from core.models.base import TimeStampedModel, UUIDModel, VersionedModel


class TaxonomyTerm(UUIDModel, TimeStampedModel, VersionedModel):
    FAMILY_CHOICES = [
        ("property_family", "Property family"),
        ("property_type", "Property type"),
        ("property_amenity", "Property amenity"),
        ("room_amenity", "Room amenity"),
        ("bed_type", "Bed type"),
        ("view_type", "View type"),
        ("meal_plan", "Meal plan"),
        ("landmark_type", "Landmark type"),
        ("language", "Language"),
        ("payment_method_at_property", "Payment method"),
        ("cancellation_tier_type", "Cancellation tier"),
        ("photo_category", "Photo category"),
        ("review_subscore", "Review subscore"),
        ("attraction_category", "Attraction category"),
        ("attraction_tag", "Attraction tag"),
    ]

    family = models.CharField(
        max_length=32,
        choices=FAMILY_CHOICES,
        db_index=True,
    )
    code = models.SlugField(max_length=80)
    label_en = models.CharField(max_length=160)
    label_am = models.CharField(max_length=160, blank=True, default="")
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
    )
    icon = models.CharField(max_length=64, blank=True, default="")
    is_filterable = models.BooleanField(default=False)
    is_paid = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = "taxonomy_term"
        unique_together = [("family", "code")]
        indexes = [
            models.Index(
                fields=["family", "active", "sort_order"], name="term_family_active_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.family}:{self.code}"


class TermVersion(models.Model):
    """Snapshot of a term on every change — audit trail for taxonomy edits."""

    term = models.ForeignKey(
        TaxonomyTerm,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    snapshot = models.JSONField()
    changed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "taxonomy_term_version"
        ordering = ["-changed_at"]
