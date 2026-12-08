"""
The one search ranking function. Composes:

    relevance     — distance decay from the anchor
    quality       — property quality_score (0..100)
    availability  — full availability for all requested nights
    price         — competitiveness vs destination median
    reviews       — rating × volume (Laplace-smoothed)
    flexibility   — cancellation policy is refundable
    reliability   — partner cancellation rate

Every weight is configurable so admin can tune without a code change
(AD-STY-14). Weights version-tagged; this module's `WEIGHTS` is the
seed.

Reference: DOC-009 §11.7.
"""

from __future__ import annotations

from dataclasses import dataclass

WEIGHTS = {
    "relevance": 0.30,
    "quality": 0.15,
    "availability": 0.15,
    "price": 0.10,
    "reviews": 0.15,
    "flexibility": 0.10,
    "reliability": 0.05,
}


@dataclass(frozen=True)
class RankingInput:
    property_id: str
    distance_m: int
    quality_score: int
    price_per_night_minor: int
    destination_median_price_minor: int
    rating_avg: float
    rating_count: int
    is_free_cancellation: bool
    partner_cancellation_rate: float  # 0..1
    is_fully_available: bool


def compute_score(inp: RankingInput, *, weights: dict | None = None) -> float:
    """
    Return a 0..1 relevance score. Higher is better.
    """
    w = weights or WEIGHTS
    return (
        w["relevance"] * _relevance(inp.distance_m)
        + w["quality"] * _quality(inp.quality_score)
        + w["availability"] * (1.0 if inp.is_fully_available else 0.0)
        + w["price"]
        * _price(inp.price_per_night_minor, inp.destination_median_price_minor)
        + w["reviews"] * _reviews(inp.rating_avg, inp.rating_count)
        + w["flexibility"] * (1.0 if inp.is_free_cancellation else 0.0)
        + w["reliability"] * (1.0 - inp.partner_cancellation_rate)
    )


def _relevance(distance_m: int) -> float:
    """Exponential decay: 0m=1.0, 500m≈0.78, 2km≈0.37, 10km≈0.006."""
    import math

    return math.exp(-distance_m / 2000.0)


def _quality(score: int) -> float:
    return max(0.0, min(1.0, score / 100.0))


def _price(price: int, median: int) -> float:
    """Cheaper than median scores higher, capped at 1.0."""
    if median <= 0 or price <= 0:
        return 0.5
    ratio = price / median
    if ratio <= 0.5:
        return 1.0
    if ratio >= 2.0:
        return 0.0
    return 1.0 - (ratio - 0.5) / 1.5


def _reviews(rating: float, count: int) -> float:
    """Laplace-smoothed: 0 reviews → 0.5, then converges to rating/10."""
    prior_weight = 5
    prior_value = 5.0  # neutral 5 on a 10-point scale
    smoothed = (rating * count + prior_value * prior_weight) / (count + prior_weight)
    return max(0.0, min(1.0, smoothed / 10.0))
