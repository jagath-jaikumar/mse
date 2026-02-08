from decimal import Decimal

from django.db import models
from django.utils import timezone

from mse.market.models.base import TimeStampedModel, _min_dec
from mse.market.models.reference import Instrument


class OracleSnapshot(TimeStampedModel):
    """
    Raw and/or derived features from your external API(s).
    """

    instrument = models.ForeignKey(
        Instrument, on_delete=models.CASCADE, related_name="oracle_snapshots"
    )
    ts = models.DateTimeField(default=timezone.now, db_index=True)

    raw = models.JSONField(default=dict, blank=True)
    derived_features = models.JSONField(default=dict, blank=True)

    source = models.CharField(max_length=64, default="api", db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["instrument", "-ts"]),
        ]

    def __str__(self) -> str:
        return f"OracleSnapshot({self.instrument.symbol} @ {self.ts.isoformat()})"


class MarketPriceTickSource(models.TextChoices):
    MARKET_MAKER = "market_maker", "Market Maker"
    TRADE = "trade", "Trade"
    ADMIN = "admin", "Admin"
    REPLAY = "replay", "Replay"


class MarketPriceTick(TimeStampedModel):
    """
    Persisted market prices (your output series), separate from the oracle.
    """

    instrument = models.ForeignKey(
        Instrument, on_delete=models.CASCADE, related_name="price_ticks"
    )
    ts = models.DateTimeField(default=timezone.now, db_index=True)

    mid = models.DecimalField(
        max_digits=18, decimal_places=6, validators=[_min_dec("0")]
    )
    bid = models.DecimalField(
        max_digits=18, decimal_places=6, validators=[_min_dec("0")]
    )
    ask = models.DecimalField(
        max_digits=18, decimal_places=6, validators=[_min_dec("0")]
    )

    last_trade_price = models.DecimalField(
        max_digits=18,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[_min_dec("0")],
    )
    volume = models.DecimalField(
        max_digits=24,
        decimal_places=6,
        default=Decimal("0"),
        validators=[_min_dec("0")],
    )

    source = models.CharField(
        max_length=32,
        choices=MarketPriceTickSource.choices,
        default=MarketPriceTickSource.MARKET_MAKER,
    )

    class Meta:
        indexes = [
            models.Index(fields=["instrument", "-ts"]),
        ]

    def __str__(self) -> str:
        return f"Tick({self.instrument.symbol} @ {self.ts.isoformat()})"
