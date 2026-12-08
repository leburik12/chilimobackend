"""
The audit log. Append-only — enforced by a BEFORE UPDATE OR DELETE trigger.

Reference: Architecture doc §9.1.
"""

from django.db import models


class AuditEvent(models.Model):
    """
    One audit event. Never updated, never deleted.
    """

    ACTION_CHOICES = [
        ("create", "Create"),
        ("update", "Update"),
        ("delete", "Delete"),
        ("status_change", "Status change"),
        ("login", "Login"),
        ("logout", "Logout"),
    ]

    id = models.BigAutoField(primary_key=True)
    actor_user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    actor_kind = models.CharField(max_length=16, default="user")
    action = models.CharField(max_length=32, choices=ACTION_CHOICES)
    entity = models.CharField(max_length=64)
    entity_id = models.UUIDField(null=True, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, null=True, default="")
    request_id = models.UUIDField(null=True, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_events"
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(
                fields=["entity", "entity_id", "occurred_at"], name="audit_entity_idx"
            ),
            models.Index(fields=["actor_user", "occurred_at"], name="audit_actor_idx"),
        ]
