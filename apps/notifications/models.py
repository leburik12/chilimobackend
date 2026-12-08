"""
Notification persistence. Every notification is a row so we have a full
audit trail of what was sent, to whom, on which channel, and when.
"""

from django.db import models

from core.models.base import TimeStampedModel, UUIDModel


class Notification(UUIDModel, TimeStampedModel):
    CHANNEL_CHOICES = [
        ("email", "Email"),
        ("sms", "SMS"),
        ("inapp", "In-app"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("sent", "Sent"),
        ("failed", "Failed"),
    ]

    user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notifications",
    )
    channel = models.CharField(max_length=16, choices=CHANNEL_CHOICES, db_index=True)
    template = models.CharField(max_length=64)
    recipient = models.CharField(max_length=320)  # email or phone
    payload = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="pending",
        db_index=True,
    )
    provider_ref = models.CharField(max_length=200, blank=True, default="")
    error = models.CharField(max_length=500, blank=True, default="")
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications_notification"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["status", "created_at"], name="notif_status_created_idx"
            ),
            models.Index(
                fields=["channel", "created_at"], name="notif_channel_created_idx"
            ),
        ]
