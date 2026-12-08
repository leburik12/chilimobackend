"""
Time helpers — date ranges, midnight-in-timezone.

Used by the pricing engine to iterate nights without off-by-one bugs.
"""
from datetime import date, timedelta


def nights_between(checkin: date, checkout: date) -> int:
    """Number of nights from checkin to checkout (exclusive of checkout)."""
    return (checkout - checkin).days


def each_night(checkin: date, checkout: date):
    """
    Yield every night in [checkin, checkout).

    The last night is checkout - 1 day. This is the canonical night iteration
    for hotels — a 2-night stay from Jan 15 to Jan 17 yields Jan 15 and Jan 16.
    """
    current = checkin
    while current < checkout:
        yield current
        current += timedelta(days=1)
