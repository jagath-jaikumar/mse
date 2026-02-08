from decimal import Decimal

from django.db import models

from mse.market.models.base import TimeStampedModel, _min_dec


class PlayerStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"
    RETIRED = "retired", "Retired"
    UNKNOWN = "unknown", "Unknown"


class Player(TimeStampedModel):
    """
    Represents a real-world sports player.
    external_id should match the ID from your chosen stats/odds API.
    """

    external_id = models.CharField(max_length=128, unique=True, db_index=True)
    sport = models.CharField(max_length=64, default="nba", db_index=True)

    name = models.CharField(max_length=255, db_index=True)
    team = models.CharField(max_length=128, blank=True, default="", db_index=True)
    position = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(
        max_length=16,
        choices=PlayerStatus.choices,
        default=PlayerStatus.UNKNOWN,
        db_index=True,
    )

    metadata = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"{self.name} ({self.team})"


class Instrument(TimeStampedModel):
    """
    The tradable instrument. In your game this is the timeless "share" for a player.
    One-to-one with Player to enforce exactly one instrument per player.
    """

    player = models.OneToOneField(
        Player, on_delete=models.PROTECT, related_name="instrument"
    )
    symbol = models.SlugField(max_length=64, unique=True, db_index=True)

    is_listed = models.BooleanField(default=True, db_index=True)

    tick_size = models.DecimalField(
        max_digits=18,
        decimal_places=6,
        default=Decimal("0.01"),
        validators=[_min_dec("0.000001")],
    )
    min_trade_size = models.DecimalField(
        max_digits=18,
        decimal_places=6,
        default=Decimal("1"),
        validators=[_min_dec("0.000001")],
    )

    def __str__(self) -> str:
        return self.symbol
