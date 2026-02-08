from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from mse.market.models.base import TimeStampedModel
from mse.market.models.reference import Instrument
from mse.market.models.trading import Trade


class LedgerUnit(models.TextChoices):
    CASH = "cash", "Cash"
    SHARES = "shares", "Shares"


class LedgerAccountType(models.TextChoices):
    # User-facing
    USER_CASH = "user_cash", "User Cash"
    USER_POSITION = "user_position", "User Position"

    # House / system
    HOUSE_CASH = "house_cash", "House Cash"
    HOUSE_INVENTORY = "house_inventory", "House Inventory"
    FEES = "fees", "Fees"
    ADJUSTMENT = "adjustment", "Adjustment"


class LedgerAccount(TimeStampedModel):
    """
    An account is a bucket of value: either cash or shares (for a given instrument).
    If unit == SHARES, instrument is required.
    """

    # owner can be a User or "System"/House; using GFK keeps it flexible.
    owner_content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, null=True, blank=True
    )
    owner_object_id = models.CharField(max_length=64, null=True, blank=True)
    owner = GenericForeignKey("owner_content_type", "owner_object_id")

    account_type = models.CharField(
        max_length=32, choices=LedgerAccountType.choices, db_index=True
    )
    unit = models.CharField(max_length=8, choices=LedgerUnit.choices, db_index=True)

    currency = models.CharField(max_length=8, blank=True, default="USD", db_index=True)
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_accounts",
    )

    name = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(unit=LedgerUnit.CASH, instrument__isnull=True)
                    | models.Q(unit=LedgerUnit.SHARES, instrument__isnull=False)
                ),
                name="ledger_account_unit_instrument_consistency",
            ),
        ]
        indexes = [
            models.Index(fields=["account_type", "unit"]),
            models.Index(fields=["instrument"]),
        ]

    def __str__(self) -> str:
        if self.unit == LedgerUnit.CASH:
            return f"LedgerAccount({self.account_type} {self.currency})"
        return f"LedgerAccount({self.account_type} {self.instrument.symbol})"


class LedgerReason(models.TextChoices):
    TRADE = "trade", "Trade"
    DEPOSIT = "deposit", "Deposit"
    WITHDRAWAL = "withdrawal", "Withdrawal"
    INITIAL_GRANT = "initial_grant", "Initial Grant"
    CORP_ACTION = "corp_action", "Corporate Action"
    ADJUSTMENT = "adjustment", "Adjustment"


class LedgerTransaction(TimeStampedModel):
    """
    A single atomic transaction that groups entries.
    """

    reason = models.CharField(
        max_length=32, choices=LedgerReason.choices, db_index=True
    )
    memo = models.CharField(max_length=255, blank=True, default="")

    # Optional linkage
    trade = models.OneToOneField(
        Trade,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_txn",
    )

    # Idempotency for posting
    idempotency_key = models.CharField(max_length=128, unique=True, db_index=True)

    def __str__(self) -> str:
        return f"LedgerTransaction({self.reason} {self.idempotency_key})"


class LedgerEntry(TimeStampedModel):
    """
    Entries sum to zero per transaction (double-entry).
    amount is signed: positive = credit, negative = debit.
    """

    transaction = models.ForeignKey(
        LedgerTransaction, on_delete=models.CASCADE, related_name="entries"
    )
    account = models.ForeignKey(
        LedgerAccount, on_delete=models.PROTECT, related_name="entries"
    )

    unit = models.CharField(max_length=8, choices=LedgerUnit.choices, db_index=True)

    # For CASH: currency is set, instrument is null; for SHARES: instrument set, currency blank/unused
    currency = models.CharField(max_length=8, blank=True, default="USD")
    instrument = models.ForeignKey(
        Instrument,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_entries",
    )

    amount = models.DecimalField(max_digits=36, decimal_places=6)  # signed

    class Meta:
        indexes = [
            models.Index(fields=["transaction"]),
            models.Index(fields=["account", "-created_at"]),
            models.Index(fields=["instrument", "-created_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(unit=LedgerUnit.CASH, instrument__isnull=True)
                    | models.Q(unit=LedgerUnit.SHARES, instrument__isnull=False)
                ),
                name="ledger_entry_unit_instrument_consistency",
            ),
        ]

    def __str__(self) -> str:
        return f"Entry({self.unit} {self.amount})"
