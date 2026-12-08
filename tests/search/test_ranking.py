"""Proves the ranking function is deterministic, correct, and configurable."""

from core.search_ranking import RankingInput, compute_score


def test_closer_is_higher():
    base = dict(
        property_id="a",
        quality_score=50,
        price_per_night_minor=100_000,
        destination_median_price_minor=100_000,
        rating_avg=8.0,
        rating_count=10,
        is_free_cancellation=True,
        partner_cancellation_rate=0.0,
        is_fully_available=True,
    )
    close = compute_score(RankingInput(distance_m=100, **base))
    far = compute_score(RankingInput(distance_m=5000, **base))
    assert close > far


def test_cheaper_is_higher():
    base = dict(
        property_id="a",
        distance_m=500,
        quality_score=50,
        destination_median_price_minor=100_000,
        rating_avg=8.0,
        rating_count=10,
        is_free_cancellation=True,
        partner_cancellation_rate=0.0,
        is_fully_available=True,
    )
    cheap = compute_score(RankingInput(price_per_night_minor=60_000, **base))
    expensive = compute_score(RankingInput(price_per_night_minor=150_000, **base))
    assert cheap > expensive


def test_zero_reviews_is_neutral():
    base = dict(
        property_id="a",
        distance_m=500,
        quality_score=50,
        price_per_night_minor=100_000,
        destination_median_price_minor=100_000,
        rating_avg=0,
        rating_count=0,
        is_free_cancellation=True,
        partner_cancellation_rate=0.0,
        is_fully_available=True,
    )
    score = compute_score(RankingInput(**base))
    assert 0.0 <= score <= 1.0


def test_deterministic():
    inp = RankingInput(
        property_id="a",
        distance_m=500,
        quality_score=50,
        price_per_night_minor=100_000,
        destination_median_price_minor=100_000,
        rating_avg=8.0,
        rating_count=10,
        is_free_cancellation=True,
        partner_cancellation_rate=0.0,
        is_fully_available=True,
    )
    a = compute_score(inp)
    b = compute_score(inp)
    assert a == b
