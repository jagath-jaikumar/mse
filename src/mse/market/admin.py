# src/mse/market/admin.py
from __future__ import annotations

from django.contrib import admin
from django.db.models import Sum

from . import models


@admin.register(models.Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "team",
        "position",
        "status",
        "sport",
        "external_id",
        "created_at",
    )
    search_fields = ("name", "team", "external_id")
    list_filter = ("sport", "status", "team")
    readonly_fields = ("created_at", "updated_at")


@admin.register(models.Instrument)
class InstrumentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "symbol",
        "player",
        "is_listed",
        "tick_size",
        "min_trade_size",
        "created_at",
    )
    search_fields = ("symbol", "player__name", "player__external_id")
    list_filter = ("is_listed",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(models.OracleSnapshot)
class OracleSnapshotAdmin(admin.ModelAdmin):
    list_display = ("id", "instrument", "ts", "source", "created_at")
    list_filter = ("source", "instrument")
    search_fields = ("instrument__symbol",)
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "ts"


@admin.register(models.MarketPriceTick)
class MarketPriceTickAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "instrument",
        "ts",
        "mid",
        "bid",
        "ask",
        "last_trade_price",
        "volume",
        "source",
    )
    list_filter = ("source", "instrument")
    search_fields = ("instrument__symbol",)
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "ts"


@admin.register(models.Quote)
class QuoteAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "instrument",
        "as_of",
        "bid_price",
        "ask_price",
        "expires_at",
        "model_version",
    )
    list_filter = ("instrument", "model_version")
    search_fields = ("instrument__symbol", "params_hash")
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "as_of"


@admin.register(models.Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "instrument",
        "side",
        "order_type",
        "quantity",
        "status",
        "created_at",
    )
    list_filter = ("status", "side", "order_type", "instrument")
    search_fields = (
        "user__username",
        "user__email",
        "instrument__symbol",
        "idempotency_key",
    )
    readonly_fields = ("created_at", "updated_at")


@admin.register(models.Trade)
class TradeAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "instrument",
        "side",
        "quantity",
        "price",
        "notional",
        "executed_at",
    )
    list_filter = ("side", "instrument")
    search_fields = (
        "user__username",
        "user__email",
        "instrument__symbol",
        "idempotency_key",
    )
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "executed_at"


@admin.register(models.LedgerAccount)
class LedgerAccountAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "account_type",
        "unit",
        "currency",
        "instrument",
        "name",
        "owner_content_type",
        "owner_object_id",
        "balance_estimate",
    )
    list_filter = ("account_type", "unit", "currency", "instrument")
    search_fields = ("name", "owner_object_id")

    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Balance (sum entries)")
    def balance_estimate(self, obj: models.LedgerAccount):
        return obj.entries.aggregate(s=Sum("amount"))["s"] or 0


@admin.register(models.LedgerTransaction)
class LedgerTransactionAdmin(admin.ModelAdmin):
    list_display = ("id", "reason", "memo", "trade", "idempotency_key", "created_at")
    list_filter = ("reason",)
    search_fields = ("idempotency_key", "memo")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("trade",)


@admin.register(models.LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "transaction",
        "account",
        "unit",
        "currency",
        "instrument",
        "amount",
        "created_at",
    )
    list_filter = ("unit", "currency", "instrument")
    search_fields = ("transaction__idempotency_key", "account__name")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("transaction", "account", "instrument")


@admin.register(models.MarketMakerState)
class MarketMakerStateAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "instrument",
        "last_mid_price",
        "inventory_shares_cache",
        "cash_reserve_cache",
        "updated_at",
    )
    list_filter = ("instrument",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(models.PlayerEvent)
class PlayerEventAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "player",
        "event_type",
        "effective_at",
        "source",
        "created_at",
    )
    list_filter = ("event_type", "source")
    search_fields = ("player__name", "player__external_id")
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "effective_at"


@admin.register(models.CorporateAction)
class CorporateActionAdmin(admin.ModelAdmin):
    list_display = ("id", "instrument", "action_type", "effective_at", "created_at")
    list_filter = ("action_type", "instrument")
    search_fields = ("instrument__symbol",)
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "effective_at"
