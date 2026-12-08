"""MediaAsset — photos, video, docs. Deduplicated by sha256."""

from django.db import models

from core.models.base import TimeStampedModel, UUIDModel


class MediaAsset(UUIDModel, TimeStampedModel):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("clean", "Clean"),
        ("flagged", "Flagged"),
        ("rejected", "Rejected"),
    ]
    KIND_CHOICES = [
        ("photo", "Photo"),
        ("video", "Video"),
        ("doc", "Doc"),
        ("pdf", "PDF"),
    ]

    owner_user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="media",
    )
    kind = models.CharField(max_length=8, choices=KIND_CHOICES, default="photo")
    storage_key = models.TextField()
    storage_bucket = models.TextField()
    content_type = models.CharField(max_length=100)
    bytes = models.BigIntegerField()
    width_px = models.IntegerField(null=True, blank=True)
    height_px = models.IntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64, unique=True)
    dominant_color = models.CharField(max_length=7, blank=True, default="")
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="pending",
        db_index=True,
    )
    quality_flags = models.JSONField(default=dict)

    class Meta:
        db_table = "media_asset"

    def __str__(self) -> str:
        return f"{self.kind}:{self.sha256[:8]}"
