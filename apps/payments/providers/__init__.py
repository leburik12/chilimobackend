"""
Provider registry. Business code asks for a provider by name; this module
returns the configured one. Provider selection is centralized so switching
providers is a one-file change.
"""

from django.conf import settings

from apps.payments.providers.base import (
    InitializedPayment,
    PaymentProvider,
    PaymentProviderError,
    VerifiedPayment,
)
from apps.payments.providers.chapa import ChapaProvider
from apps.payments.providers.null import NullProvider

_PROVIDERS = {
    "chapa": ChapaProvider,
    "null": NullProvider,
}


def get_provider() -> PaymentProvider:
    """Return the configured provider. Default: null (dev/test)."""
    name = getattr(settings, "PAYMENT_PROVIDER", "null")
    cls = _PROVIDERS.get(name)
    if cls is None:
        raise PaymentProviderError(f"Unknown PAYMENT_PROVIDER: {name}")
    return cls()


__all__ = [
    "InitializedPayment",
    "VerifiedPayment",
    "PaymentProvider",
    "PaymentProviderError",
    "get_provider",
]
