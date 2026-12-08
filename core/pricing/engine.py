"""
THE price function.

Every surface — search card, property page, checkout, admin quote — calls
compute_stay_price(). No other module multiplies an amount. This is the
single point of pricing truth (ADR-0004, DOC-009 §11.2).

Design rules:
- All money is integer minor units (cents / santim). Never Decimal, never float.
- Occupancy pricing: price_1 / price_2 / price_3 / price_4 in RateNight.
- Child pricing by age band; extra-bed charges; promotions; taxes; fees.
- The function returns a PriceBreakdown with a line-by-line audit trail.
  That breakdown is what gets stored in bookings_order_item.quote_snapshot.
- Given the same inputs, the function returns the same outputs. It reads
  only its arguments — no ORM lookups inside. Callers pass in the RateNight
  and InventoryNight rows they already fetched.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable, Sequence

from core.utils.time import each_night, nights_between


# ---------------------------------------------------------------------------
# Data contracts
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PriceLine:
    """A single line item in the breakdown."""
    label: str
    amount_minor: int


@dataclass(frozen=True)
class PriceBreakdown:
    """The full price calculation with audit trail.

    Stored verbatim in bookings_order_item.quote_snapshot. Every field is
    integer minor units except currency and lines[].label.
    """
    currency: str
    lines: list[PriceLine]
    subtotal_minor: int
    taxes_minor: int
    fees_minor: int
    discount_minor: int
    total_minor: int
    nights: int
    guests_adults: int
    guests_children: int
    checkin: date
    checkout: date

    def to_snapshot(self) -> dict:
        """JSON-serialisable shape for bookings_order_item.quote_snapshot."""
        return {
            "currency": self.currency,
            "lines": [{"label": l.label, "amount_minor": l.amount_minor} for l in self.lines],
            "subtotal_minor": self.subtotal_minor,
            "taxes_minor": self.taxes_minor,
            "fees_minor": self.fees_minor,
            "discount_minor": self.discount_minor,
            "total_minor": self.total_minor,
            "nights": self.nights,
            "guests_adults": self.guests_adults,
            "guests_children": self.guests_children,
            "checkin": self.checkin.isoformat(),
            "checkout": self.checkout.isoformat(),
        }


@dataclass(frozen=True)
class RateNightInput:
    """Caller-supplied shape of one night's rate. Mirrors stays.RateNight
    but decoupled so the pricing engine has no ORM imports."""
    night_date: date
    price_1_minor: int
    price_2_minor: int | None
    price_3_minor: int | None
    price_4_minor: int | None
    currency: str
    min_stay: int = 1
    max_stay: int | None = None
    closed: bool = False


@dataclass(frozen=True)
class FeeInput:
    """One mandatory fee configured by the partner. Mirrors stays.PropertyFee."""
    label: str
    basis: str           # 'per_night' | 'per_stay' | 'per_person' | 'per_person_night'
    amount_minor: int
    currency: str


@dataclass(frozen=True)
class TaxRuleInput:
    """One tax rule (country-specific)."""
    name: str
    rate_pct_bp: int          # basis points (10% = 1000, 15% = 1500)
    inclusive: bool           # True if prices already include this tax
    basis: str                # 'subtotal' (only supported basis for now)


@dataclass(frozen=True)
class PromotionInput:
    """One promotion that may apply to this stay."""
    code: str
    discount_pct_bp: int | None     # basis points off subtotal
    discount_minor: int | None      # flat amount off subtotal
    min_nights: int | None = None   # only applies if stay length >= this
    stacking_rule: str = "exclusive"  # 'exclusive' | 'additive'


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class PricingError(Exception):
    """Base for pricing-related failures."""


class NoAvailabilityError(PricingError):
    """A night is closed or inventory exhausted."""


class MinStayViolationError(PricingError):
    """Stay length below the rate plan's min_stay."""


class MaxStayViolationError(PricingError):
    """Stay length above the rate plan's max_stay."""


# ---------------------------------------------------------------------------
# The one function
# ---------------------------------------------------------------------------

def compute_stay_price(
    *,
    checkin: date,
    checkout: date,
    adults: int,
    children: int,
    rate_nights: Sequence[RateNightInput],
    fees: Iterable[FeeInput] = (),
    taxes: Iterable[TaxRuleInput] = (),
    promotions: Iterable[PromotionInput] = (),
    currency: str,
) -> PriceBreakdown:
    """
    Compute the full price of a stay.

    Parameters
    ----------
    checkin, checkout : date
        The night range is [checkin, checkout). `checkout` is the morning of
        departure — the last night is checkout - 1 day.
    adults, children : int
        Occupancy for the room. `adults >= 1`, `children >= 0`.
    rate_nights : Sequence[RateNightInput]
        One row per night in [checkin, checkout). Order does not matter —
        the engine indexes them by date.
    fees, taxes, promotions : iterables
        Applied in the order listed. Taxes are computed on the taxed base
        (subtotal - discount). Promotions apply before taxes (industry standard).
    currency : str
        ISO-4217 code. Must match every rate_night and fee.

    Returns
    -------
    PriceBreakdown
        Full audit trail, ready to be stored in quote_snapshot.

    Raises
    ------
    PricingError (or subclass) on invalid input or rule violations.
    """
    # ---- 0. Validate basics ----
    if adults < 1:
        raise PricingError("At least one adult is required.")
    if children < 0:
        raise PricingError("Children count cannot be negative.")
    if checkin >= checkout:
        raise PricingError("Check-in must be before check-out.")
    nights = nights_between(checkin, checkout)
    if nights < 1:
        raise PricingError("At least one night is required.")
    if nights > 30:
        raise PricingError("Maximum stay is 30 nights.")
    total_guests = adults + children
    if total_guests < 1:
        raise PricingError("At least one guest is required.")

    # ---- 1. Index rate nights by date; validate completeness ----
    by_date: dict[date, RateNightInput] = {rn.night_date: rn for rn in rate_nights}
    expected_dates = list(each_night(checkin, checkout))
    missing = [d for d in expected_dates if d not in by_date]
    if missing:
        raise NoAvailabilityError(
            f"Missing rate for night(s): {', '.join(d.isoformat() for d in missing)}"
        )

    # ---- 2. Enforce closed / min / max stay ----
    any_min = 1
    any_max: int | None = None
    for d in expected_dates:
        rn = by_date[d]
        if rn.closed:
            raise NoAvailabilityError(f"Night {d.isoformat()} is closed.")
        if rn.min_stay > nights:
            raise MinStayViolationError(
                f"Night {d.isoformat()} requires at least {rn.min_stay} nights."
            )
        any_min = max(any_min, rn.min_stay)
        if rn.max_stay is not None:
            any_max = rn.max_stay if any_max is None else min(any_max, rn.max_stay)
    if any_max is not None and nights > any_max:
        raise MaxStayViolationError(f"This rate allows at most {any_max} nights.")

    # ---- 3. Sum nightly base price (occupancy-aware) ----
    subtotal = 0
    lines: list[PriceLine] = []
    for d in expected_dates:
        rn = by_date[d]
        if rn.currency != currency:
            raise PricingError(
                f"Currency mismatch: rate is {rn.currency}, expected {currency}."
            )
        night_price = _occupancy_price(rn, adults)
        subtotal += night_price
        lines.append(PriceLine(
            label=f"Night {d.isoformat()} ({adults} adult{'s' if adults != 1 else ''})",
            amount_minor=night_price,
        ))

    # ---- 4. Extra-guest charges (adults above base 2) ----
    # Occupancy pricing already encodes adult 1/2/3/4. Extra-bed charges for
    # children over the room's max occupancy are handled by the caller
    # supplying a rate_night that reflects the actual occupancy. This block
    # is a hook for future extra-bed logic and is currently a no-op.
    extra_bed_charges = 0

    # ---- 5. Child charges (age-band pricing) ----
    # At launch, children stay free unless the partner adds explicit child
    # pricing in a future schema field. The charge hook exists so this is
    # a single-line change when that lands.
    child_charges = 0

    pre_discount_subtotal = subtotal + extra_bed_charges + child_charges

    # ---- 6. Apply promotions ----
    discount_total = 0
    for promo in promotions:
        if promo.min_nights is not None and nights < promo.min_nights:
            continue
        if promo.discount_pct_bp is not None:
            discount_total += (pre_discount_subtotal * promo.discount_pct_bp) // 10_000
        elif promo.discount_minor is not None:
            discount_total += promo.discount_minor
        lines.append(PriceLine(
            label=f"Promotion {promo.code}",
            amount_minor=-_last_discount(promo, pre_discount_subtotal),
        ))

    discount_total = min(discount_total, pre_discount_subtotal)
    taxable_base = pre_discount_subtotal - discount_total

    # ---- 7. Taxes ----
    tax_total = 0
    inclusive_tax_total = 0
    for t in taxes:
        if t.basis != "subtotal":
            continue
        tax_amount = (taxable_base * t.rate_pct_bp) // 10_000
        if t.inclusive:
            inclusive_tax_total += tax_amount
        else:
            tax_total += tax_amount
            lines.append(PriceLine(label=f"Tax: {t.name}", amount_minor=tax_amount))

    # ---- 8. Mandatory fees ----
    fee_total = 0
    for f in fees:
        if f.currency != currency:
            raise PricingError(f"Fee {f.label} currency mismatch.")
        fee_amount = _fee_amount(f, nights, adults, children)
        fee_total += fee_amount
        lines.append(PriceLine(label=f"Fee: {f.label}", amount_minor=fee_amount))

    # ---- 9. Total ----
    # Inclusive taxes are already inside the subtotal; they are reported for
    # transparency but not added to the total.
    total = taxable_base + tax_total + fee_total

    return PriceBreakdown(
        currency=currency,
        lines=lines,
        subtotal_minor=pre_discount_subtotal,
        taxes_minor=tax_total + inclusive_tax_total,
        fees_minor=fee_total,
        discount_minor=discount_total,
        total_minor=total,
        nights=nights,
        guests_adults=adults,
        guests_children=children,
        checkin=checkin,
        checkout=checkout,
    )


# ---------------------------------------------------------------------------
# Helpers (private)
# ---------------------------------------------------------------------------

def _occupancy_price(rn: RateNightInput, adults: int) -> int:
    """Pick the price tier for `adults`. Falls back to the highest defined tier."""
    if adults <= 1:
        return rn.price_1_minor
    if adults == 2 and rn.price_2_minor is not None:
        return rn.price_2_minor
    if adults == 3 and rn.price_3_minor is not None:
        return rn.price_3_minor
    if adults >= 4 and rn.price_4_minor is not None:
        return rn.price_4_minor
    # Fall back to the highest defined tier at or below `adults`
    for tier, price in ((4, rn.price_4_minor), (3, rn.price_3_minor),
                        (2, rn.price_2_minor)):
        if price is not None and adults >= tier:
            return price
    return rn.price_1_minor


def _fee_amount(f: FeeInput, nights: int, adults: int, children: int) -> int:
    if f.basis == "per_stay":
        return f.amount_minor
    if f.basis == "per_night":
        return f.amount_minor * nights
    if f.basis == "per_person":
        return f.amount_minor * (adults + children)
    if f.basis == "per_person_night":
        return f.amount_minor * (adults + children) * nights
    raise PricingError(f"Unknown fee basis: {f.basis}")


def _last_discount(promo: PromotionInput, base: int) -> int:
    if promo.discount_pct_bp is not None:
        return (base * promo.discount_pct_bp) // 10_000
    if promo.discount_minor is not None:
        return promo.discount_minor
    return 0