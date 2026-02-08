from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from mse.market.models import (
    Instrument,
    LedgerAccount,
    LedgerAccountType,
    LedgerEntry,
    LedgerReason,
    LedgerTransaction,
    LedgerUnit,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    Quote,
    Trade,
)


class TradeError(Exception):
    pass


@dataclass(frozen=True)
class ExecutionResult:
    order: Order
    trade: Trade
    ledger_txn: LedgerTransaction


def _account_balance(account: LedgerAccount) -> Decimal:
    s = account.entries.aggregate(s=Sum("amount"))["s"]
    return s if s is not None else Decimal("0")


def _get_or_create_user_cash_account(user, currency: str = "USD") -> LedgerAccount:
    user_ct = ContentType.objects.get_for_model(user.__class__)
    acct, _ = LedgerAccount.objects.get_or_create(
        owner_content_type=user_ct,
        owner_object_id=str(user.pk),
        account_type=LedgerAccountType.USER_CASH,
        unit=LedgerUnit.CASH,
        currency=currency,
        instrument=None,
        defaults={"name": f"{user.pk} CASH {currency}"},
    )
    return acct


def _get_or_create_user_position_account(user, instrument: Instrument) -> LedgerAccount:
    user_ct = ContentType.objects.get_for_model(user.__class__)
    acct, _ = LedgerAccount.objects.get_or_create(
        owner_content_type=user_ct,
        owner_object_id=str(user.pk),
        account_type=LedgerAccountType.USER_POSITION,
        unit=LedgerUnit.SHARES,
        currency="",
        instrument=instrument,
        defaults={"name": f"{user.pk} POS {instrument.symbol}"},
    )
    return acct


def _get_or_create_house_cash_account(currency: str = "USD") -> LedgerAccount:
    # House accounts have no owner
    acct, _ = LedgerAccount.objects.get_or_create(
        owner_content_type=None,
        owner_object_id=None,
        account_type=LedgerAccountType.HOUSE_CASH,
        unit=LedgerUnit.CASH,
        currency=currency,
        instrument=None,
        defaults={"name": f"HOUSE CASH {currency}"},
    )
    return acct


def _get_or_create_house_inventory_account(instrument: Instrument) -> LedgerAccount:
    acct, _ = LedgerAccount.objects.get_or_create(
        owner_content_type=None,
        owner_object_id=None,
        account_type=LedgerAccountType.HOUSE_INVENTORY,
        unit=LedgerUnit.SHARES,
        currency="",
        instrument=instrument,
        defaults={"name": f"HOUSE INV {instrument.symbol}"},
    )
    return acct


def _quantize_to_tick(price: Decimal, tick: Decimal) -> Decimal:
    # Conservatively quantize down to the nearest tick.
    if tick <= 0:
        return price
    q = (price / tick).to_integral_value(rounding="ROUND_DOWN")
    return q * tick


@transaction.atomic
def post_trade_against_house(
    *,
    user,
    instrument: Instrument,
    side: str,
    quantity: Decimal,
    quote: Optional[Quote] = None,
    order_type: str = OrderType.MARKET,
    limit_price: Optional[Decimal] = None,
    currency: str = "USD",
    order_idempotency_key: str,
    trade_idempotency_key: str,
) -> ExecutionResult:
    """
    Atomically:
      Order -> Trade -> LedgerTransaction -> 4 LedgerEntry

    - User BUY: user pays cash, receives shares; house receives cash, gives shares (inventory can go negative if you allow minting).
    - User SELL: user gives shares, receives cash; house gives cash, receives shares.

    Concurrency strategy:
      - lock user accounts (cash + position)
      - lock house accounts (cash + inventory)
      - validate balances after locks
    """
    if side not in (OrderSide.BUY, OrderSide.SELL):
        raise TradeError("Invalid side")
    if quantity <= 0:
        raise TradeError("Quantity must be > 0")
    if quantity < instrument.min_trade_size:
        raise TradeError("Quantity below min_trade_size")

    # Determine execution price
    if quote is not None and quote.instrument_id != instrument.id:
        raise TradeError("Quote does not match instrument")

    if order_type == OrderType.LIMIT and limit_price is None:
        raise TradeError("limit_price required for LIMIT orders")

    # Use quote if provided, otherwise caller provides limit/market logic externally.
    if quote is None:
        if limit_price is None:
            raise TradeError("quote or limit_price required")
        px = limit_price
    else:
        px = quote.ask_price if side == OrderSide.BUY else quote.bid_price
        if quote.expires_at and timezone.now() > quote.expires_at:
            raise TradeError("Quote expired")

    px = _quantize_to_tick(Decimal(px), Decimal(instrument.tick_size))
    if px <= 0:
        raise TradeError("Invalid price")

    notional = (Decimal(quantity) * px).quantize(Decimal("0.000001"))

    # Create or fetch Order (idempotent-ish)
    try:
        order, created = Order.objects.get_or_create(
            idempotency_key=order_idempotency_key,
            defaults={
                "user": user,
                "instrument": instrument,
                "side": side,
                "order_type": order_type,
                "quantity": quantity,
                "limit_price": limit_price,
                "status": OrderStatus.PENDING,
            },
        )
    except IntegrityError as e:
        raise TradeError("Order idempotency_key conflict") from e

    if not created:
        # If already filled, return existing execution
        if hasattr(order, "trade"):
            return ExecutionResult(
                order=order, trade=order.trade, ledger_txn=order.trade.ledger_txn
            )
        # If existing pending order mismatches request, reject
        if (
            order.user_id != user.id
            or order.instrument_id != instrument.id
            or order.side != side
        ):
            raise TradeError("Idempotency key already used for a different order")

    # Lock accounts for consistent balance checks and posting
    user_cash = _get_or_create_user_cash_account(user, currency=currency)
    user_pos = _get_or_create_user_position_account(user, instrument)
    house_cash = _get_or_create_house_cash_account(currency=currency)
    house_inv = _get_or_create_house_inventory_account(instrument)

    # Select for update to lock rows
    user_cash = LedgerAccount.objects.select_for_update().get(pk=user_cash.pk)
    user_pos = LedgerAccount.objects.select_for_update().get(pk=user_pos.pk)
    house_cash = LedgerAccount.objects.select_for_update().get(pk=house_cash.pk)
    house_inv = LedgerAccount.objects.select_for_update().get(pk=house_inv.pk)

    # Validate balances
    if side == OrderSide.BUY:
        if _account_balance(user_cash) < notional:
            order.status = OrderStatus.REJECTED
            order.reject_reason = "Insufficient cash"
            order.save(update_fields=["status", "reject_reason", "updated_at"])
            raise TradeError("Insufficient cash")
    else:
        if _account_balance(user_pos) < Decimal(quantity):
            order.status = OrderStatus.REJECTED
            order.reject_reason = "Insufficient shares"
            order.save(update_fields=["status", "reject_reason", "updated_at"])
            raise TradeError("Insufficient shares")

    # Limit checks (if limit order and quote-based pricing)
    if order_type == OrderType.LIMIT and limit_price is not None:
        if side == OrderSide.BUY and px > Decimal(limit_price):
            order.status = OrderStatus.REJECTED
            order.reject_reason = "Limit price too low"
            order.save(update_fields=["status", "reject_reason", "updated_at"])
            raise TradeError("Limit price too low")
        if side == OrderSide.SELL and px < Decimal(limit_price):
            order.status = OrderStatus.REJECTED
            order.reject_reason = "Limit price too high"
            order.save(update_fields=["status", "reject_reason", "updated_at"])
            raise TradeError("Limit price too high")

    # Create Trade (idempotent)
    try:
        trade = Trade.objects.create(
            order=order,
            quote=quote,
            instrument=instrument,
            user=user,
            side=side,
            quantity=quantity,
            price=px,
            notional=notional,
            executed_at=timezone.now(),
            idempotency_key=trade_idempotency_key,
        )
    except IntegrityError as e:
        # If a retry created the trade already, fetch it
        existing = Trade.objects.filter(idempotency_key=trade_idempotency_key).first()
        if existing is not None:
            return ExecutionResult(
                order=order, trade=existing, ledger_txn=existing.ledger_txn
            )
        raise TradeError("Trade idempotency_key conflict") from e

    # LedgerTransaction + 4 entries
    ledger_txn = LedgerTransaction.objects.create(
        reason=LedgerReason.TRADE,
        memo=f"Trade {trade.id}",
        trade=trade,
        idempotency_key=f"ledger:{trade_idempotency_key}",
    )

    # Cash and shares legs
    if side == OrderSide.BUY:
        # User: cash -, shares +
        # House: cash +, inv -
        LedgerEntry.objects.bulk_create(
            [
                LedgerEntry(
                    transaction=ledger_txn,
                    account=user_cash,
                    unit=LedgerUnit.CASH,
                    currency=currency,
                    instrument=None,
                    amount=-notional,
                ),
                LedgerEntry(
                    transaction=ledger_txn,
                    account=house_cash,
                    unit=LedgerUnit.CASH,
                    currency=currency,
                    instrument=None,
                    amount=notional,
                ),
                LedgerEntry(
                    transaction=ledger_txn,
                    account=user_pos,
                    unit=LedgerUnit.SHARES,
                    currency="",
                    instrument=instrument,
                    amount=Decimal(quantity),
                ),
                LedgerEntry(
                    transaction=ledger_txn,
                    account=house_inv,
                    unit=LedgerUnit.SHARES,
                    currency="",
                    instrument=instrument,
                    amount=-Decimal(quantity),
                ),
            ]
        )
    else:
        # User: shares -, cash +
        # House: shares +, cash -
        LedgerEntry.objects.bulk_create(
            [
                LedgerEntry(
                    transaction=ledger_txn,
                    account=user_pos,
                    unit=LedgerUnit.SHARES,
                    currency="",
                    instrument=instrument,
                    amount=-Decimal(quantity),
                ),
                LedgerEntry(
                    transaction=ledger_txn,
                    account=house_inv,
                    unit=LedgerUnit.SHARES,
                    currency="",
                    instrument=instrument,
                    amount=Decimal(quantity),
                ),
                LedgerEntry(
                    transaction=ledger_txn,
                    account=user_cash,
                    unit=LedgerUnit.CASH,
                    currency=currency,
                    instrument=None,
                    amount=notional,
                ),
                LedgerEntry(
                    transaction=ledger_txn,
                    account=house_cash,
                    unit=LedgerUnit.CASH,
                    currency=currency,
                    instrument=None,
                    amount=-notional,
                ),
            ]
        )

    # Mark order filled
    order.status = OrderStatus.FILLED
    order.save(update_fields=["status", "updated_at"])

    return ExecutionResult(order=order, trade=trade, ledger_txn=ledger_txn)
