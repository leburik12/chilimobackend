"""
Null payment provider. Always succeeds immediately.

Use in dev, test, and CI. In production, CHAPA is the real provider and
NULL must not be configured.
"""

from __future__ import annotations

from apps.payments.providers.base import InitializedPayment, VerifiedPayment


class NullProvider:
    name = "null"

    def initialize(
        self,
        *,
        amount_minor,
        currency,
        email,
        first_name,
        last_name,
        phone_number,
        tx_ref,
        callback_url,
        return_url,
        title,
        description,
        meta=None,
    ) -> InitializedPayment:
        return InitializedPayment(
            checkout_url=f"https://null.local/pay/{tx_ref}",
            tx_ref=tx_ref,
            provider_ref=f"null-{tx_ref}",
        )

    def verify(self, *, tx_ref: str) -> VerifiedPayment:
        return VerifiedPayment(
            status="success",
            amount_minor=0,  # ignored by null provider
            currency="ETB",
            tx_ref=tx_ref,
            provider_ref=f"null-{tx_ref}",
            raw={"provider": "null"},
        )
