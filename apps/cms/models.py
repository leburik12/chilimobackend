"""
CMS — dynamic page content.

The naive `page_name, image, header_text` in one row breaks the moment
you need multiple locales, multiple images per page, A/B variants, or a
draft vs. published distinction. This model handles all four:

- `Page`   — one per slug (home, stays_landing, destination_lalibela)
- `Slot`   — one per (page, slot_key, locale, variant)

Adding the 47th block on /stays is an INSERT, not a migration.
Adding Amharic is an INSERT, not a migration.
A/B testing the hero is an INSERT, not a migration.
"""

from django.db import models

from core.models.base import (
    AuditModel,
    SoftDeleteModel,
    TimeStampedModel,
    UUIDModel,
    VersionedModel,
)


class Page(UUIDModel, TimeStampedModel, SoftDeleteModel, AuditModel, VersionedModel):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("published", "Published"),
        ("archived", "Archived"),
    ]

    slug = models.SlugField(max_length=120, unique=True)
    title = models.CharField(max_length=200, blank=True, default="")
    locale_default = models.CharField(max_length=8, default="en")
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="draft",
        db_index=True,
    )

    class Meta:
        db_table = "cms_page"

    def __str__(self) -> str:
        return self.slug


class Slot(UUIDModel, TimeStampedModel):
    KIND_CHOICES = [
        ("text", "Text"),
        ("richtext", "Rich text"),
        ("image", "Image"),
        ("image_pair", "Image pair"),
        ("video", "Video"),
        ("cta", "CTA"),
        ("json", "JSON"),
    ]

    page = models.ForeignKey(
        Page,
        on_delete=models.CASCADE,
        related_name="slots",
    )
    slot_key = models.SlugField(max_length=80)
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    locale = models.CharField(max_length=8, default="en", db_index=True)
    variant = models.CharField(max_length=32, default="default")
    value_text = models.TextField(blank=True, default="")
    value_json = models.JSONField(null=True, blank=True)
    media = models.ForeignKey(
        "media.MediaAsset",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    is_draft = models.BooleanField(default=True, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cms_slot"
        unique_together = [("page", "slot_key", "locale", "variant")]
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(kind__in=["text", "richtext"], value_text__gt="")
                    | models.Q(
                        kind__in=["image", "image_pair", "video", "cta"],
                        media__isnull=False,
                    )
                    | models.Q(kind="json", value_json__isnull=False)
                ),
                name="slot_value_present",
            ),
        ]
        indexes = [
            models.Index(
                fields=["page", "locale", "is_draft"],
                name="slot_page_locale_draft_idx",
            ),
        ]
