"""Events — Event, Session, TicketType, Ticket."""
from django.db import models

from core.models.base import (
    AuditModel,
    SoftDeleteModel,
    TimeStampedModel,
    UUIDModel,
    VersionedModel,
)


class Event(UUIDModel, TimeStampedModel, SoftDeleteModel, AuditModel, VersionedModel):
    STATUS_CHOICES = [("draft", "Draft"), ("published", "Published"),
                      ("archived", "Archived")]
    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=200)
    name_am = models.CharField(max_length=200, blank=True, default="")
    destination = models.ForeignKey(
        "geo.Destination", on_delete=models.PROTECT, related_name="events",
    )
    description = models.TextField(blank=True, default="")
    cover_media = models.ForeignKey(
        "media.MediaAsset", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="draft", db_index=True,
    )

    class Meta:
        db_table = "events_event"


class Session(UUIDModel, TimeStampedModel):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="sessions")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    venue_name = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "events_session"
        constraints = [
            models.CheckConstraint(
                check=models.Q(ends_at__gt=models.F("starts_at")),
                name="session_ends_after_starts",
            ),
        ]


class TicketType(UUIDModel, TimeStampedModel):
    session = models.ForeignKey(
        Session, on_delete=models.CASCADE, related_name="ticket_types",
    )
    name = models.CharField(max_length=120)
    price_minor = models.BigIntegerField()
    currency = models.CharField(max_length=3)
    capacity = models.PositiveIntegerField()
    seats_sold = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "events_ticket_type"
        constraints = [
            models.CheckConstraint(
                check=models.Q(seats_sold__lte=models.F("capacity")),
                name="ticket_seats_le_capacity",
            ),
            models.CheckConstraint(
                check=models.Q(price_minor__gte=0), name="ticket_price_non_negative",
            ),
        ]


class Ticket(UUIDModel, TimeStampedModel):
    ticket_type = models.ForeignKey(
        TicketType, on_delete=models.PROTECT, related_name="tickets",
    )
    order_item = models.ForeignKey(
        "bookings.OrderItem", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="event_tickets",
    )
    holder_name = models.CharField(max_length=200, blank=True, default="")
    qr_code = models.CharField(max_length=64, unique=True)

    class Meta:
        db_table = "events_ticket"