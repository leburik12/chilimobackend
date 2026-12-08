"""
Notification dispatch — the one entry point for every email, SMS, and in-app
notification in the system.

Business code calls `enqueue(template=..., recipient=..., payload=..., channels=...)`.
This module writes a `Notification` row for each channel and dispatches to the
appropriate channel adapter.

Reference: Architecture doc §9.4.
"""

from __future__ import annotations

from typing import Iterable, Protocol

from django.conf import settings

from apps.notifications.channels.email import EmailChannel
from apps.notifications.channels.inapp import InAppChannel
from apps.notifications.channels.sms import SMSChannel
from apps.notifications.models import Notification


class Channel(Protocol):
    name: str

    def send(self, *, template: str, recipient: str, payload: dict) -> str:
        """Send and return a provider reference. Raise on failure."""


_CHANNELS: dict[str, Channel] = {
    "email": EmailChannel(),
    "sms": SMSChannel(),
    "inapp": InAppChannel(),
}


def enqueue(
    *,
    template: str,
    recipient: str,
    payload: dict,
    channels: Iterable[str] = ("email",),
    user_id=None,
) -> list[Notification]:
    """
    Persist one Notification per channel, then attempt to send it.

    Failures are logged on the row (`status='failed'`, `error=...`) and do
    not raise — the caller can retry via a sweeper. That's the correct
    semantic: a failed email must not roll back a booking.
    """
    rows: list[Notification] = []
    for channel_name in channels:
        row = Notification.objects.create(
            user_id=user_id,
            channel=channel_name,
            template=template,
            recipient=recipient,
            payload=payload,
            status="pending",
        )
        rows.append(row)
        _attempt_send(row)
    return rows


def _attempt_send(row: Notification) -> None:
    channel = _CHANNELS.get(row.channel)
    if channel is None:
        row.status = "failed"
        row.error = f"Unknown channel: {row.channel}"
        row.save(update_fields=["status", "error"])
        return
    try:
        ref = channel.send(
            template=row.template, recipient=row.recipient, payload=row.payload
        )
    except Exception as e:  # noqa: BLE001 — we record everything
        row.status = "failed"
        row.error = str(e)[:500]
        row.save(update_fields=["status", "error"])
        return
    row.status = "sent"
    row.provider_ref = ref or ""
    row.sent_at = __import__("django.utils.timezone", fromlist=["now"]).now()
    row.save(update_fields=["status", "provider_ref", "sent_at"])
