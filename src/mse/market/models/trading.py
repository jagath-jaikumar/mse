from django.conf import settings
from django.db import models
from django.utils import timezone

from mse.market.models.base import TimeStampedModel, _min_dec
from mse.market.models.reference import Instrument


class Quote(TimeStampedModel):
    """
    Market maker quote snapshot.
    """

    instrument = models.ForeignKey(
        Instrument, on_delete=models.CASCADE, related_name="quotes"
    )
    as_of = models.DateTimeField(default=timezone.now, db_index=True)

    bid_price = models.DecimalField(
        max_digits=18, decimal_places=6, validators=[_min_dec("0")]
    )
    ask_price = models.DecimalField(
        max_digits=18, decimal_places=6, validators=[_min_dec("0")]
    )

    bid_size = models.DecimalField(
        max_digits=24,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[_min_dec("0.000001")],
    )
    ask_size = models.DecimalField(
        max_digits=24,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[_min_dec("0.000001")],
    )

    model_version = models.CharField(max_length=64, default="v1")
    params_hash = models.CharField(max_length=128, blank=True, default="")
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["instrument", "-as_of"]),
        ]

    def __str__(self) -> str:
        return f"Quote({self.instrument.symbol} @ {self.as_of.isoformat()})"


class OrderSide(models.TextChoices):
    BUY = "buy", "Buy"
    SELL = "sell", "Sell"


class OrderType(models.TextChoices):
    MARKET = "market", "Market"
    LIMIT = "limit", "Limit"


class OrderStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    FILLED = "filled", "Filled"
    CANCELED = "canceled", "Canceled"
    REJECTED = "rejected", "Rejected"


class Order(TimeStampedModel):
    """
    User intent. In a house-quoted market, this is mostly for auditing and idempotency.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mse_orders"
    )
    instrument = models.ForeignKey(
        Instrument, on_delete=models.PROTECT, related_name="orders"
    )

    side = models.CharField(max_length=4, choices=OrderSide.choices, db_index=True)
    order_type = models.CharField(
        max_length=6, choices=OrderType.choices, default=OrderType.MARKET
    )

    quantity = models.DecimalField(
        max_digits=24, decimal_places=6, validators=[_min_dec("0.000001")]
    )

    limit_price = models.DecimalField(
        max_digits=18,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[_min_dec("0")],
    )

    status = models.CharField(
        max_length=16,
        choices=OrderStatus.choices,
        default=OrderStatus.PENDING,
        db_index=True,
    )
    reject_reason = models.CharField(max_length=255, blank=True, default="")

    # Useful for retries from the client without double-creating orders
    idempotency_key = models.CharField(
        max_length=128, blank=True, default="", db_index=True
    )

    class Meta:
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["instrument", "-created_at"]),
            models.Index(fields=["idempotency_key"]),
        ]

    def __str__(self) -> str:
        return f"Order({self.user_id} {self.side} {self.quantity} {self.instrument.symbol})"


class Trade(TimeStampedModel):
    """
    Execution record. Always against the house in your market-maker design.
    """

    order = models.OneToOneField(
        Order, on_delete=models.PROTECT, related_name="trade", null=True, blank=True
    )
    quote = models.ForeignKey(
        Quote, on_delete=models.PROTECT, related_name="trades", null=True, blank=True
    )

    instrument = models.ForeignKey(
        Instrument, on_delete=models.PROTECT, related_name="trades"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mse_trades"
    )

    side = models.CharField(max_length=4, choices=OrderSide.choices, db_index=True)
    quantity = models.DecimalField(
        max_digits=24, decimal_places=6, validators=[_min_dec("0.000001")]
    )
    price = models.DecimalField(
        max_digits=18, decimal_places=6, validators=[_min_dec("0")]
    )

    notional = models.DecimalField(
        max_digits=24, decimal_places=6, validators=[_min_dec("0")]
    )

    executed_at = models.DateTimeField(default=timezone.now, db_index=True)

    # Execution idempotency (separate from Order) for robustness
    idempotency_key = models.CharField(max_length=128, unique=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["instrument", "-executed_at"]),
            models.Index(fields=["user", "-executed_at"]),
        ]

    def __str__(self) -> str:
        return f"Trade({self.instrument.symbol} {self.side} {self.quantity} @ {self.price})"
