"""ARI change log + iCal feeds."""
from django.db import models

from core.models.base import UUIDModel


class AriChangeLog(models.Model):
    SOURCE_CHOICES = [
        ("partner", "Partner"),
        ("channel_manager", "Channel manager"),
        ("admin", "Admin"),
        ("system", "System"),
    ]
    entity = models.CharField(max_length=32)
    entity_key = models.JSONField()
    source = models.CharField(max_length=16, choices=SOURCE_CHOICES)
    actor_user = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
    )
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "stays_ari_change_log"
        indexes = [
            models.Index(fields=["entity", "changed_at"], name="ari_log_entity_idx"),
        ]


class ICalFeed(UUIDModel):
    room_type = models.ForeignKey(
        "stays.RoomType", on_delete=models.CASCADE, related_name="ical_feeds",
    )
    url = models.TextField()
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_status = models.CharField(max_length=16, blank=True, default="")
    conflicts = models.JSONField(default=list)

    class Meta:
        db_table = "stays_ical_feed"