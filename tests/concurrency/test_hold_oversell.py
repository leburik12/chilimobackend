"""
Concurrency test — the one that matters.

Given: 1 unit of RoomType X on night 2027-01-15.
When:  N threads concurrently call reserve_hold(quantity=1).
Then:  exactly 1 succeeds; the rest fail with ConflictError.
And:   units_held == 1 (never more).

If this test fails, the entire product thesis (never oversell) is wrong.
It must pass. Every run.
"""
from __future__ import annotations

import threading
import uuid
from datetime import date, timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.stays.models import InventoryNight, StayHold
from apps.stays.services.inventory import (
    ConflictError,
    confirm_hold,
    reserve_hold,
    sweep_expired_holds,
)


@pytest.mark.django_db(transaction=True)
def test_concurrent_reserve_never_oversells(make_room_type_with_inventory):
    room_type, night = make_room_type_with_inventory(
        units_total=1, night=date(2027, 1, 15),
    )

    successes: list[str] = []
    conflicts: list[str] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def attempt() -> None:
        session = uuid.uuid4()
        try:
            reserve_hold(
                session_id=session,
                room_type_id=room_type.id,
                nights=[night],
                quantity=1,
            )
            with lock:
                successes.append(str(session))
        except ConflictError:
            with lock:
                conflicts.append(str(session))
        except BaseException as e:  # noqa: BLE001
            with lock:
                errors.append(e)
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt) for _ in range(100)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Unexpected errors: {errors}"
    assert len(successes) == 1, f"Expected 1 success, got {len(successes)}"
    assert len(conflicts) == 99, f"Expected 99 conflicts, got {len(conflicts)}"

    inv = InventoryNight.objects.get(room_type=room_type, night_date=night)
    assert inv.units_held == 1
    assert inv.units_sold == 0
    assert StayHold.objects.filter(released_at__isnull=True).count() == 1


@pytest.mark.django_db(transaction=True)
def test_hold_and_confirm_cycles(make_room_type_with_inventory):
    room_type, night = make_room_type_with_inventory(
        units_total=3, night=date(2027, 1, 16),
    )

    holds = reserve_hold(
        session_id=uuid.uuid4(),
        room_type_id=room_type.id,
        nights=[night],
        quantity=2,
    )
    inv = InventoryNight.objects.get(room_type=room_type, night_date=night)
    assert inv.units_held == 2
    assert inv.units_sold == 0

    confirm_hold([h.id for h in holds])
    inv.refresh_from_db()
    assert inv.units_held == 0
    assert inv.units_sold == 2


@pytest.mark.django_db(transaction=True)
def test_expired_hold_released_by_sweeper(make_room_type_with_inventory):
    room_type, night = make_room_type_with_inventory(
        units_total=1, night=date(2027, 1, 17),
    )

    reserve_hold(
        session_id=uuid.uuid4(),
        room_type_id=room_type.id,
        nights=[night],
        quantity=1,
        ttl_minutes=0,
    )
    StayHold.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

    released = sweep_expired_holds()
    assert released == 1

    inv = InventoryNight.objects.get(room_type=room_type, night_date=night)
    assert inv.units_held == 0
