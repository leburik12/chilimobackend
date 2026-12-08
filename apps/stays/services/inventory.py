"""
THE inventory hold kernel.

Every Reserve action goes through this file. The three concurrency
mechanisms — row locks, transactional confirm, expiry sweep — live here
and only here (DOC-009 §11.1, ADR-0003).

Guarantees:
- inventory_night.units_total - units_sold - units_held >= 0
  is enforced by the DB CHECK `inv_never_negative`. If a bug tries to
  violate it, Postgres aborts the transaction.
- Concurrent reserves on the same night serialize on `SELECT ... FOR UPDATE`.
- A hold either fully succeeds (all nights) or fully fails (none).
- Expiry is released by the sweeper job and lazily on read.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Sequence

from django.db import transaction
from django.utils import timezone

from apps.stays.models import InventoryNight, Property, RoomType, StayHold


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class InventoryError(Exception):
    """Base for inventory failures."""


class ConflictError(InventoryError):
    """A requested night is not available in the requested quantity."""


class InvalidHoldError(InventoryError):
    """The hold id(s) are invalid or already consumed."""


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

HOLD_TTL_MINUTES = 15   # DOC-009 §8.4 — configurable at launch


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def reserve_hold(
    *,
    session_id: uuid.UUID,
    room_type_id: uuid.UUID,
    nights: Sequence[date],
    quantity: int,
    ttl_minutes: int = HOLD_TTL_MINUTES,
) -> list[StayHold]:
    """
    Reserve `quantity` units of a room type for every night in `nights`.

    Atomic: either every night gets its hold or none does. Uses
    SELECT ... FOR UPDATE on the inventory rows in date order to avoid
    deadlocks with concurrent reserves on overlapping date ranges.

    Raises ConflictError if any night lacks `quantity` availability.
    """
    if quantity < 1:
        raise InventoryError("quantity must be >= 1")
    if not nights:
        raise InventoryError("nights cannot be empty")
    if len(set(nights)) != len(nights):
        raise InventoryError("nights contains duplicates")

    room_type = _get_room_type_or_raise(room_type_id)
    ordered = sorted(nights)
    expires_at = timezone.now() + timedelta(minutes=ttl_minutes)

    with transaction.atomic():
        # Lock every inventory row for these dates in a single query,
        # in deterministic order (ordered ascending by date).
        rows = (
            InventoryNight.objects
            .select_for_update()
            .filter(room_type=room_type, night_date__in=ordered)
            .order_by("night_date")
        )
        by_date = {r.night_date: r for r in rows}

        # Check completeness: every requested night must have an inventory row.
        missing = [d for d in ordered if d not in by_date]
        if missing:
            raise ConflictError(
                f"No inventory row for night(s): "
                f"{', '.join(d.isoformat() for d in missing)}"
            )

        # Check availability for every night.
        for d in ordered:
            row = by_date[d]
            if row.closed:
                raise ConflictError(f"Night {d.isoformat()} is closed.")
            sellable = row.units_total - row.units_sold - row.units_held
            if sellable < quantity:
                raise ConflictError(
                    f"Only {sellable} unit(s) available on {d.isoformat()}, "
                    f"requested {quantity}."
                )

        # All nights available — increment held and create holds.
        holds: list[StayHold] = []
        for d in ordered:
            row = by_date[d]
            row.units_held = row.units_held + quantity
            row.save(update_fields=["units_held"])

            holds.append(StayHold.objects.create(
                session_id=session_id,
                property=room_type.property,
                room_type=room_type,
                night_date=d,
                quantity=quantity,
                expires_at=expires_at,
            ))

        return holds


def confirm_hold(hold_ids: Sequence[uuid.UUID]) -> None:
    """
    Convert holds to sold. Called from the payment success path.

    Atomic. Locks every inventory row touched by these holds, moves
    units_held -> units_sold, marks holds released. If any row would
    violate the CHECK constraint, the whole transaction rolls back.
    """
    if not hold_ids:
        raise InvalidHoldError("hold_ids cannot be empty")

    now = timezone.now()
    with transaction.atomic():
        holds = list(
            StayHold.objects
            .select_for_update()
            .filter(id__in=hold_ids, released_at__isnull=True)
        )
        if len(holds) != len(set(hold_ids)):
            raise InvalidHoldError("One or more holds are missing or already released.")

        # Group by (room_type, night_date) in case a caller passes duplicates.
        to_increment: dict[tuple[uuid.UUID, date], int] = {}
        for h in holds:
            if h.expires_at <= now:
                raise InvalidHoldError(f"Hold {h.id} has expired.")
            to_increment[(h.room_type_id, h.night_date)] = (
                to_increment.get((h.room_type_id, h.night_date), 0) + h.quantity
            )

        # Lock and update inventory rows in date order.
        for (room_type_id, night_date), qty in sorted(
            to_increment.items(), key=lambda x: x[0][1]
        ):
            row = (
                InventoryNight.objects
                .select_for_update()
                .get(room_type_id=room_type_id, night_date=night_date)
            )
            row.units_held = max(row.units_held - qty, 0)
            row.units_sold = row.units_sold + qty
            row.save(update_fields=["units_held", "units_sold"])

        # Mark holds released.
        StayHold.objects.filter(id__in=[h.id for h in holds]).update(
            released_at=now
        )


def release_hold(hold_ids: Sequence[uuid.UUID]) -> int:
    """
    Release holds without confirming. Called from cancellation, timeout,
    or explicit user action.

    Returns the number of units released back to availability.
    """
    if not hold_ids:
        return 0

    now = timezone.now()
    released_units = 0
    with transaction.atomic():
        holds = list(
            StayHold.objects
            .select_for_update()
            .filter(id__in=hold_ids, released_at__isnull=True)
        )
        if not holds:
            return 0

        to_decrement: dict[tuple[uuid.UUID, date], int] = {}
        for h in holds:
            to_decrement[(h.room_type_id, h.night_date)] = (
                to_decrement.get((h.room_type_id, h.night_date), 0) + h.quantity
            )

        for (room_type_id, night_date), qty in sorted(
            to_decrement.items(), key=lambda x: x[0][1]
        ):
            row = (
                InventoryNight.objects
                .select_for_update()
                .get(room_type_id=room_type_id, night_date=night_date)
            )
            row.units_held = max(row.units_held - qty, 0)
            row.save(update_fields=["units_held"])
            released_units += qty

        StayHold.objects.filter(id__in=[h.id for h in holds]).update(
            released_at=now
        )

    return released_units


def sweep_expired_holds(batch_size: int = 500) -> int:
    """
    Release all holds past their `expires_at`. Called every minute by
    jobs/hold_sweeper.py. Also acts as a safety net if lazy release
    on read misses a row.

    Returns the number of holds released.
    """
    now = timezone.now()
    expired_ids = list(
        StayHold.objects
        .filter(released_at__isnull=True, expires_at__lte=now)
        .values_list("id", flat=True)[:batch_size]
    )
    if not expired_ids:
        return 0
    release_hold(expired_ids)
    return len(expired_ids)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _get_room_type_or_raise(room_type_id: uuid.UUID) -> RoomType:
    try:
        return RoomType.objects.alive().select_related("property").get(id=room_type_id)
    except RoomType.DoesNotExist:
        raise InventoryError(f"RoomType {room_type_id} not found.")