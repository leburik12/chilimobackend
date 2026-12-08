"""Custom fields — MoneyField and CurrencyField always travel together."""

from django.db import models


class CurrencyField(models.CharField):
    """ISO-4217 3-letter code."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_length", 3)
        super().__init__(*args, **kwargs)


class MoneyField(models.BigIntegerField):
    """
    Monetary amount in minor units (cents / santim).

    Never a Decimal, never a Float. All arithmetic in integer minor units.
    Always paired with a CurrencyField column.
    """

    description = "Monetary amount in minor units."
