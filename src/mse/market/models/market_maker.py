from decimal import Decimal

from django.db import models

from mse.market.models.base import TimeStampedModel, _min_dec
from mse.market.models.reference import Instrument


class MarketMakerState(TimeStampedModel):
    """
    Optional cached state for the market maker. Ledger remains canonical truth.
    """

    instrument = models.OneToOneField(
        Instrument, on_delete=models.CASCADE, related_name="mm_state"
    )

    last_mid_price = models.DecimalField(
        max_digits=18,
        decimal_places=6,
        default=Decimal("0"),
        validators=[_min_dec("0")],
    )

    # Optional caches (can be recomputed from ledger)
    inventory_shares_cache = models.DecimalField(
        max_digits=36, decimal_places=6, default=Decimal("0")
    )
    cash_reserve_cache = models.DecimalField(
        max_digits=36, decimal_places=6, default=Decimal("0")
    )

    params = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"MMState({self.instrument.symbol})"
