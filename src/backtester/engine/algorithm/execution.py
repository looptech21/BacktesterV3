"""LEAN cost models and lossless order-event capture for the equity strategy."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any


def install_cost_models(
    security: Any, execution: Any, slippage_by_order: dict[int, float], share_units: Callable[[], int] = lambda: 1
) -> None:
    """Install models after LEAN's AlgorithmImports path has been resolved."""
    from AlgorithmImports import CashAmount, FeeModel, OrderFee

    per_share = execution.commission_per_share
    minimum = execution.min_commission
    rate = execution.slippage_bps / 10_000

    class EquityCommission(FeeModel):
        def get_order_fee(self, parameters):
            quantity = abs(float(parameters.Order.Quantity)) / share_units()
            return OrderFee(CashAmount(max(minimum, quantity * per_share), "USD"))

        GetOrderFee = get_order_fee

    class EquitySlippage:
        def get_slippage_approximation(self, asset, order):
            # LEAN applies the direction itself. The recorded amount is already
            # included in the execution price and must not be deducted twice.
            per_share_cost = float(asset.Price) * rate
            slippage_by_order[int(order.Id)] = per_share_cost
            return per_share_cost

        GetSlippageApproximation = get_slippage_approximation

    security.SetFeeModel(EquityCommission())
    security.SetSlippageModel(EquitySlippage())


_ORDER_STATUSES = {
    0: "new",
    1: "submitted",
    2: "partiallyfilled",
    3: "filled",
    5: "canceled",
    6: "none",
    7: "invalid",
    8: "cancelpending",
    9: "updatesubmitted",
}


def order_status(status: Any) -> str:
    try:
        return _ORDER_STATUSES.get(int(status), str(status).lower())
    except (TypeError, ValueError):
        return str(status).split(".")[-1].lower().replace("_", "")


def utc_iso(value: datetime | None) -> str:
    if value is None:
        return ""
    utc = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    return utc.isoformat()


def snapshot_event(event: Any, seq: int, clock: datetime) -> dict[str, Any]:
    """Copy LEAN values before looking up a strategy intent or touching holdings."""
    fee = getattr(event, "OrderFee", None)
    cash = getattr(fee, "Value", fee)
    amount = getattr(cash, "Amount", None)
    symbol = getattr(event, "Symbol", "")
    filled = float(getattr(event, "FillQuantity", 0))
    return {
        "event_seq": seq,
        "order_id": int(event.OrderId),
        "order_event_id": int(getattr(event, "Id", getattr(event, "OrderEventId", 0))),
        "order_status": order_status(event.Status),
        "symbol": str(getattr(symbol, "Value", symbol)).upper(),
        "event_ts_utc": utc_iso(getattr(event, "UtcTime", None) or clock),
        "fill_quantity": int(filled) if filled.is_integer() else filled,
        "fill_price": float(getattr(event, "FillPrice", 0)),
        "fee": float(amount) if amount is not None else None,
        "fee_currency": str(getattr(cash, "Currency", "")),
        "message": str(getattr(event, "Message", "") or ""),
    }
