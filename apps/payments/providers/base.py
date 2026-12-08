"""
The payment provider interface. Every provider implements `initialize()`
and `verify()`. The interface is what the payment service calls — it never
imports a specific provider.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class InitializedPayment:
    checkout_url: str
    tx_ref: str
    provider_ref: str


@dataclass(frozen=True)
class VerifiedPayment:
    status: str  # 'success' | 'failed' | 'pending'
    amount_minor: int
    currency: str
    tx_ref: str
    provider_ref: str
    raw: dict


class PaymentProviderError(Exception):
    """Base for provider failures."""


class PaymentProvider(Protocol):
    name: str

    def initialize(
        self,
        *,
        amount_minor: int,
        currency: str,
        email: str,
        first_name: str,
        last_name: str,
        phone_number: str,
        tx_ref: str,
        callback_url: str,
        return_url: str,
        title: str,
        description: str,
        meta: dict | None = None,
    ) -> InitializedPayment: ...

    def verify(self, *, tx_ref: str) -> VerifiedPayment: ...
