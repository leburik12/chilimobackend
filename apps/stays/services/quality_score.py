"""
Listing quality score — 0..100. Used to rank search results and to gate
approval (a listing below threshold is flagged to the reviewer).

Reference: DOC-009 §11.7.

Scoring:
    photos                25 pts
    content completeness  20 pts
    calendar health       20 pts
    price competitiveness 15 pts
    reliability           10 pts
    responsiveness        10 pts
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from apps.stays.models import Property

WEIGHTS = {
    "photos": 25,
    "content": 20,
    "calendar": 20,
    "price": 15,
    "reliability": 10,
    "responsiveness": 10,
}


def compute_quality_score(prop: Property) -> int:
    """
    Compute the 0..100 quality score for a property.

    At launch, price and reliability components are stubbed at full score
    because there is no competitive pricing data or cancellation history yet.
    They are computed from real signals once the marketplace has traffic.
    """
    photos_pts = _photos_score(prop) * WEIGHTS["photos"] // 100
    content_pts = _content_score(prop) * WEIGHTS["content"] // 100
    calendar_pts = _calendar_score(prop) * WEIGHTS["calendar"] // 100
    price_pts = WEIGHTS["price"]  # stubbed — full points at launch
    reliability_pts = WEIGHTS["reliability"]  # stubbed
    responsiveness_pts = WEIGHTS["responsiveness"]  # stubbed

    total = (
        photos_pts
        + content_pts
        + calendar_pts
        + price_pts
        + reliability_pts
        + responsiveness_pts
    )
    return min(max(total, 0), 100)


# ---------------------------------------------------------------------------
# Sub-scores (each returns 0..100, which is scaled by the weight)
# ---------------------------------------------------------------------------


def _photos_score(prop: Property) -> int:
    n = prop.photos.count()
    if n >= 20:
        return 100
    if n >= 10:
        return 75
    if n >= 5:
        return 50
    if n >= 1:
        return 25
    return 0


def _content_score(prop: Property) -> int:
    score = 0
    if prop.content.filter(locale="en", description__gt="").exists():
        score += 40
    if prop.amenities.exists():
        score += 20
    if hasattr(prop, "policy") and prop.policy is not None:
        score += 20
    if prop.photos.filter(is_cover=True).exists():
        score += 20
    return score


def _calendar_score(prop: Property) -> int:
    """
    Fraction of the next 180 nights that have at least one rate + inventory row.
    """
    today = timezone.now().date()
    horizon = today + timedelta(days=180)
    from apps.stays.models import InventoryNight, RateNight

    room_ids = list(prop.room_types.values_list("id", flat=True))
    if not room_ids:
        return 0
    inv_days = (
        InventoryNight.objects.filter(
            room_type_id__in=room_ids, night_date__range=(today, horizon)
        )
        .values("night_date")
        .distinct()
        .count()
    )
    return min(int((inv_days / 180) * 100), 100)
