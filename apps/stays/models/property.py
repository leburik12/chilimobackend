"""Property + content, policy, fees, amenities, contacts, photos."""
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
from core.models.managers import SoftDeleteManager


class Property(
    UUIDModel,
    TimeStampedModel,
    SoftDeleteModel,
    AuditModel,
    VersionedModel,
    LocatableModel,
):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("submitted", "Submitted"),
        ("in_review", "In review"),
        ("needs_changes", "Needs changes"),
        ("rejected", "Rejected"),
        ("scheduled_live", "Scheduled live"),
        ("live", "Live"),
        ("paused", "Paused"),
        ("suspended", "Suspended"),
        ("delisted", "Delisted"),
    ]
    STAR_SOURCE_CHOICES = [("official", "Official"), ("self", "Self"), ("none", "None")]

    partner = models.ForeignKey(
        "accounts.Partner", on_delete=models.PROTECT, related_name="properties",
    )
    type = models.ForeignKey(
        "taxonomy.TaxonomyTerm", on_delete=models.PROTECT, related_name="+",
    )
    family = models.ForeignKey(
        "taxonomy.TaxonomyTerm", on_delete=models.PROTECT, related_name="+",
    )

    slug = models.SlugField(max_length=160, unique=True)
    name = models.CharField(max_length=200)
    name_am = models.CharField(max_length=200, blank=True, default="")

    star_rating = models.PositiveSmallIntegerField(null=True, blank=True)
    star_source = models.CharField(
        max_length=8, choices=STAR_SOURCE_CHOICES, default="none",
    )
    year_opened = models.PositiveSmallIntegerField(null=True, blank=True)
    year_renovated = models.PositiveSmallIntegerField(null=True, blank=True)
    total_rooms = models.PositiveIntegerField(null=True, blank=True)

    country = models.CharField(max_length=2)
    destination = models.ForeignKey(
        "geo.Destination", on_delete=models.PROTECT, related_name="properties",
    )
    city = models.CharField(max_length=120, blank=True, default="")
    street_address = models.CharField(max_length=240, blank=True, default="")
    directions = models.TextField(blank=True, default="")
    postal_code = models.CharField(max_length=32, blank=True, default="")
    location_accuracy_m = models.PositiveIntegerField(default=300)

    contract_currency = models.CharField(max_length=3)
    timezone = models.CharField(max_length=64, default="Africa/Addis_Ababa")

    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="draft", db_index=True,
    )
    quality_score = models.PositiveSmallIntegerField(default=0)
    go_live_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict)


    class Meta:
        db_table = "stays_property"
        indexes = [
            models.Index(fields=["partner", "status"], name="prop_partner_status_idx"),
            models.Index(fields=["destination", "status"], name="prop_dest_status_idx"),
            models.Index(fields=["quality_score"], name="prop_quality_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(star_rating__isnull=True)
                    | models.Q(star_rating__gte=1, star_rating__lte=5)
                ),
                name="prop_star_rating_range",
            ),
            models.CheckConstraint(
                check=(
                    models.Q(year_renovated__isnull=True)
                    | models.Q(year_opened__isnull=True)
                    | models.Q(year_renovated__gte=models.F("year_opened"))
                ),
                name="prop_renovated_after_opened",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class PropertyContent(models.Model):
    property = models.ForeignKey(
        Property, on_delete=models.CASCADE, related_name="content",
    )
    locale = models.CharField(max_length=8)
    summary = models.CharField(max_length=200, blank=True, default="")
    description = models.TextField(blank=True, default="")
    neighbourhood = models.TextField(blank=True, default="")

    class Meta:
        db_table = "stays_property_content"
        unique_together = [("property", "locale")]


class PropertyPolicy(models.Model):
    property = models.OneToOneField(
        Property, on_delete=models.CASCADE, related_name="policy",
    )
    checkin_from = models.TimeField(null=True, blank=True)
    checkin_until = models.TimeField(null=True, blank=True)
    checkout_until = models.TimeField(null=True, blank=True)
    min_checkin_age = models.PositiveSmallIntegerField(default=18)
    children_allowed = models.BooleanField(default=True)
    pets_policy = models.CharField(max_length=32, default="not_allowed")
    house_rules = models.TextField(blank=True, default="")
    deposit_amount_minor = models.BigIntegerField(null=True, blank=True)
    deposit_currency = models.CharField(max_length=3, blank=True, default="")

    class Meta:
        db_table = "stays_property_policy"


class PropertyFee(UUIDModel):
    BASIS_CHOICES = [
        ("per_night", "Per night"),
        ("per_stay", "Per stay"),
        ("per_person", "Per person"),
        ("per_person_night", "Per person per night"),
    ]
    property = models.ForeignKey(
        Property, on_delete=models.CASCADE, related_name="fees",
    )
    fee_type = models.CharField(max_length=32)
    label = models.CharField(max_length=120)
    basis = models.CharField(max_length=16, choices=BASIS_CHOICES)
    amount_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)

    class Meta:
        db_table = "stays_property_fee"


class PropertyAmenity(models.Model):
    property = models.ForeignKey(
        Property, on_delete=models.CASCADE, related_name="amenities",
    )
    term = models.ForeignKey("taxonomy.TaxonomyTerm", on_delete=models.PROTECT)
    is_paid = models.BooleanField(default=False)

    class Meta:
        db_table = "stays_property_amenity"
        unique_together = [("property", "term")]


class PropertyContact(UUIDModel):
    ROLE_CHOICES = [
        ("primary", "Primary"),
        ("guest", "Guest"),
        ("reservations", "Reservations"),
        ("finance", "Finance"),
    ]
    property = models.ForeignKey(
        Property, on_delete=models.CASCADE, related_name="contacts",
    )
    role = models.CharField(max_length=32, choices=ROLE_CHOICES)
    channel = models.CharField(max_length=16)
    value = models.CharField(max_length=200)
    visible_to_guests = models.BooleanField(default=False)

    class Meta:
        db_table = "stays_property_contact"


class PropertyPhoto(models.Model):
    property = models.ForeignKey(
        Property, on_delete=models.CASCADE, related_name="photos",
    )
    media = models.ForeignKey("media.MediaAsset", on_delete=models.PROTECT)
    category = models.ForeignKey("taxonomy.TaxonomyTerm", on_delete=models.PROTECT)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_cover = models.BooleanField(default=False)
    room_type = models.ForeignKey(
        "stays.RoomType", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="photos",
    )

    class Meta:
        db_table = "stays_property_photo"
        unique_together = [("property", "media")]
        indexes = [
            models.Index(fields=["property", "sort_order"],
                         name="prop_photo_sort_idx"),
        ]