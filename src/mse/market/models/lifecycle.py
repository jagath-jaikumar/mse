from django.db import models
from django.utils import timezone

from mse.market.models.base import TimeStampedModel
from mse.market.models.reference import Player, Instrument


class PlayerEventType(models.TextChoices):
    INJURY = "injury", "Injury"
    RETURN = "return", "Return"
    TRADED = "traded", "Traded"
    SUSPENSION = "suspension", "Suspension"
    RETIREMENT = "retirement", "Retirement"
    OTHER = "other", "Other"


class PlayerEvent(TimeStampedModel):
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="events")
    event_type = models.CharField(
        max_length=32, choices=PlayerEventType.choices, db_index=True
    )
    effective_at = models.DateTimeField(default=timezone.now, db_index=True)

    severity = models.CharField(max_length=32, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    source = models.CharField(max_length=64, default="api", db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["player", "-effective_at"]),
        ]

    def __str__(self) -> str:
        return f"PlayerEvent({self.player.name} {self.event_type})"


class CorporateActionType(models.TextChoices):
    SPLIT = "split", "Split"
    REBASE = "rebase", "Rebase"
    FREEZE = "freeze", "Freeze"
    DELIST = "delist", "Delist"
    RELIST = "relist", "Relist"


class CorporateAction(TimeStampedModel):
    instrument = models.ForeignKey(
        Instrument, on_delete=models.CASCADE, related_name="corporate_actions"
    )
    action_type = models.CharField(
        max_length=16, choices=CorporateActionType.choices, db_index=True
    )
    effective_at = models.DateTimeField(default=timezone.now, db_index=True)

    parameters = models.JSONField(default=dict, blank=True)
    memo = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["instrument", "-effective_at"]),
        ]

    def __str__(self) -> str:
        return f"CorporateAction({self.instrument.symbol} {self.action_type})"
