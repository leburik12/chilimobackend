"""
Chapa payment provider.

Reference: Chapa API docs (Initialize Transaction, Verify Transaction).

Config:
    CHAPA_SECRET_KEY — from the Chapa dashboard (Settings → API)
    CHAPA_BASE_URL   — defaults to https://api.chapa.co/v1
"""

from __future__ import annotations

import requests
from django.conf import settings

from apps.payments.providers.base import (
    InitializedPayment,
    PaymentProviderError,
    VerifiedPayment,
)


class ChapaProvider:
    name = "chapa"

    def __init__(self) -> None:
        self.secret_key = getattr(settings, "CHAPA_SECRET_KEY", "")
        self.base_url = getattr(settings, "CHAPA_BASE_URL", "https://api.chapa.co/v1")
        if not self.secret_key:
            raise PaymentProviderError(
                "CHAPA_SECRET_KEY is not configured. Set it in env or use NullProvider."
            )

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
        # Chapa expects amount as a decimal string (e.g. "100.00"), not minor units.
        amount_decimal = f"{amount_minor / 100:.2f}"
        payload = {
            "amount": amount_decimal,
            "currency": currency,
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
            "phone_number": phone_number,
            "tx_ref": tx_ref,
            "callback_url": callback_url,
            "return_url": return_url,
            "customization": {"title": title, "description": description},
        }
        if meta:
            payload["meta"] = meta

        try:
            resp = requests.post(
                f"{self.base_url}/transaction/initialize",
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.secret_key}",
                    "Content-Type": "application/json",
                },
                timeout=15,
            )
        except requests.RequestException as e:
            raise PaymentProviderError(f"Chapa unreachable: {e}") from e

        body = resp.json()
        if resp.status_code != 200 or body.get("status") != "success":
            raise PaymentProviderError(
                f"Chapa initialize failed: {body.get('message', body)}"
            )
        data = body.get("data") or {}
        return InitializedPayment(
            checkout_url=data["checkout_url"],
            tx_ref=tx_ref,
            provider_ref=data.get("reference", ""),
        )

    def verify(self, *, tx_ref: str) -> VerifiedPayment:
        try:
            resp = requests.get(
                f"{self.base_url}/transaction/verify/{tx_ref}",
                headers={"Authorization": f"Bearer {self.secret_key}"},
                timeout=15,
            )
        except requests.RequestException as e:
            raise PaymentProviderError(f"Chapa unreachable: {e}") from e

        body = resp.json()
        # A 404 with "Payment not paid yet" is a valid pending state
        if (
            resp.status_code == 404
            and "not paid yet" in (body.get("message") or "").lower()
        ):
            return VerifiedPayment(
                status="pending",
                amount_minor=0,
                currency="ETB",
                tx_ref=tx_ref,
                provider_ref="",
                raw=body,
            )
        if resp.status_code != 200 or body.get("status") != "success":
            raise PaymentProviderError(
                f"Chapa verify failed: {body.get('message', body)}"
            )
        data = body.get("data") or {}
        # Convert the decimal amount string back to minor units
        amount_str = str(data.get("amount", "0"))
        try:
            amount_minor = int(round(float(amount_str) * 100))
        except (ValueError, TypeError):
            amount_minor = 0
        return VerifiedPayment(
            status=data.get("status", "pending"),
            amount_minor=amount_minor,
            currency=data.get("currency", "ETB"),
            tx_ref=data.get("tx_ref", tx_ref),
            provider_ref=data.get("reference", ""),
            raw=data,
        )
