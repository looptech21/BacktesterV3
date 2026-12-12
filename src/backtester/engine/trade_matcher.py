"""FIFO trade matching — entry fills matched to exit fills.

Ported from BacktesterV2/reporting/trade_matcher.py.
Handles multi-fill round-trips, lot tracking, and violation reporting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from math import isfinite
from typing import Any


@dataclass(frozen=True)
class MatchingResult:
    trades: list[dict[str, Any]]
    violations: list[dict[str, Any]]
    num_open_lots_end: int
    num_fills: int
    num_closed_trades: int
    open_lots: list[dict[str, Any]] = field(default_factory=list)

    @property
    def open_qty_end(self) -> int:
        return sum(lot["remaining_qty"] for lot in self.open_lots)


def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def _sort_key_fill(item: dict[str, Any]) -> tuple[datetime, int, int]:
    # Callback order resolves simultaneous fills, including older orders filled late.
    return (
        _parse_dt(item.get("fill_ts_utc")) or datetime.min.replace(tzinfo=UTC),
        int(item.get("event_seq") or item.get("order_id") or 0),
        int(item.get("order_event_id") or 0),
    )


def _allocate_cost(remaining_cost: float, matched: int, remaining_qty: int) -> float:
    """Give the last match any rounding residual on this specific fill."""
    return remaining_cost if matched == remaining_qty else remaining_cost * (matched / remaining_qty)


def match_trades_fifo(
    fills: list[dict[str, Any]],
    config: Any | None = None,
) -> MatchingResult:
    sorted_fills = sorted(fills, key=_sort_key_fill)
    open_lots: dict[str, list[dict[str, Any]]] = {}
    trades: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()
    trade_seq = 1

    for fill in sorted_fills:
        order_id = int(fill.get("order_id") or 0)
        event_id = int(fill.get("order_event_id") or 0)
        if order_id and event_id:
            key = order_id, event_id
            if key in seen:
                violations.append({"type": "fill_schema", "reason": "duplicate_order_event", "fill": fill})
                continue
            seen.add(key)
        for issue in fill.get("execution_issues", []):
            violations.append({"type": "execution", "reason": issue, "fill": fill})

        symbol = str(fill.get("symbol", "")).upper()
        if not symbol:
            violations.append({"type": "fill_schema", "reason": "missing_symbol", "fill": fill})
            continue

        role = str(fill.get("role", "")).lower()
        side = str(fill.get("side", "")).upper()
        raw_qty = float(fill.get("qty", 0) or 0)
        if not raw_qty.is_integer():
            violations.append({"type": "fill_schema", "reason": "non_integer_qty", "fill": fill})
            continue
        qty = int(raw_qty)
        price = float(fill.get("fill_price", 0.0) or 0.0)
        fee = float(fill.get("fee", 0.0) or 0.0)
        slippage = float(fill.get("slippage", 0.0) or 0.0)
        if qty <= 0:
            violations.append({"type": "fill_schema", "reason": "non_positive_qty", "fill": fill})
            continue
        if not isfinite(price) or price <= 0 or not isfinite(fee) or not isfinite(slippage) or slippage < 0:
            violations.append({"type": "fill_schema", "reason": "invalid_price_or_cost", "fill": fill})
            continue
        if "fill_quantity" in fill and float(fill["fill_quantity"]) != (qty if side == "BUY" else -qty):
            violations.append({"type": "fill_schema", "reason": "inconsistent_signed_qty", "fill": fill})
            continue

        if role == "entry" and side == "BUY":
            open_lots.setdefault(symbol, []).append(
                {
                    "symbol": symbol,
                    "setup_type": str(fill.get("setup_type", "unknown")),
                    "setup_lot_id": str(fill.get("setup_lot_id", "")),
                    "entry_stage": int(fill.get("entry_stage", 0) or 0),
                    "stop_mode": str(fill.get("stop_mode", "")),
                    "entry_signal_ts_utc": str(fill.get("signal_ts_utc", "")),
                    "entry_fill_ts_utc": str(fill.get("fill_ts_utc", "")),
                    "entry_price": price,
                    "remaining_qty": qty,
                    "remaining_entry_fee": fee,
                    "remaining_entry_slippage": slippage,
                    "scan_day": str(fill.get("scan_day", "")),
                    "trade_day": str(fill.get("trade_day", "")),
                    "experiment_id": str(fill.get("experiment_id", "")),
                    "entry_order_id": order_id,
                    "entry_order_event_id": event_id,
                    "rule_version": str(fill.get("rule_version", "")),
                }
            )
            continue

        if role != "exit" or side != "SELL":
            violations.append({
                "type": "fill_schema",
                "reason": "unexpected_role_or_side",
                "symbol": symbol,
                "role": role,
                "side": side,
                "fill": fill,
            })
            continue

        remaining_exit = qty
        remaining_exit_fee = fee
        remaining_exit_slippage = slippage
        symbol_lots = open_lots.setdefault(symbol, [])
        target_lot_id = str(fill.get("setup_lot_id", "") or "")
        underflow_reason = "exit_larger_than_open_lots" if symbol_lots else "exit_without_open_lot"

        while remaining_exit > 0 and symbol_lots:
            lot_idx = 0
            if target_lot_id:
                lot_idx = -1
                for idx, candidate in enumerate(symbol_lots):
                    if (
                        str(candidate.get("setup_lot_id", "")) == target_lot_id
                        and int(candidate.get("remaining_qty", 0)) > 0
                    ):
                        lot_idx = idx
                        break
                if lot_idx < 0:
                    underflow_reason = "exit_lot_id_not_found"
                    break

            lot = symbol_lots[lot_idx]
            matched = min(remaining_exit, int(lot["remaining_qty"]))
            if matched <= 0:
                symbol_lots.pop(lot_idx)
                continue

            entry_fee_alloc = _allocate_cost(lot["remaining_entry_fee"], matched, lot["remaining_qty"])
            exit_fee_alloc = _allocate_cost(remaining_exit_fee, matched, remaining_exit)
            entry_slip = _allocate_cost(lot["remaining_entry_slippage"], matched, lot["remaining_qty"])
            exit_slip = _allocate_cost(remaining_exit_slippage, matched, remaining_exit)
            remaining_exit_fee -= exit_fee_alloc
            remaining_exit_slippage -= exit_slip
            remaining_exit -= matched
            lot["remaining_entry_fee"] -= entry_fee_alloc
            lot["remaining_entry_slippage"] -= entry_slip
            lot["remaining_qty"] -= matched
            # LEAN embeds slippage in both fill prices. Report the estimated
            # pre-slippage result for attribution, leaving net PnL unchanged.
            pnl_gross = (price - float(lot["entry_price"])) * matched
            pnl_net = pnl_gross - entry_fee_alloc - exit_fee_alloc

            entry_fill_dt = _parse_dt(lot["entry_fill_ts_utc"])
            exit_fill_dt = _parse_dt(fill.get("fill_ts_utc"))
            holding_minutes = None
            if entry_fill_dt and exit_fill_dt:
                holding_minutes = max(0.0, (exit_fill_dt - entry_fill_dt).total_seconds() / 60.0)
            return_pct = 0.0
            if float(lot["entry_price"]) > 0:
                return_pct = (price / float(lot["entry_price"])) - 1.0

            trade = {
                "trade_id": f"T{trade_seq:08d}",
                "experiment_id": lot["experiment_id"],
                "symbol": symbol,
                "setup_type": lot["setup_type"],
                "setup_lot_id": lot.get("setup_lot_id", ""),
                "entry_stage": int(lot.get("entry_stage", 0) or 0),
                "stop_mode": lot.get("stop_mode", ""),
                "entry_signal_ts_utc": lot["entry_signal_ts_utc"],
                "entry_fill_ts_utc": lot["entry_fill_ts_utc"],
                "entry_price": float(lot["entry_price"]),
                "entry_qty": matched,
                "exit_fill_ts_utc": str(fill.get("fill_ts_utc", "")),
                "exit_price": price,
                "exit_qty": matched,
                "qty": matched,
                "entry_fee": entry_fee_alloc,
                "exit_fee": exit_fee_alloc,
                "entry_slippage": entry_slip,
                "exit_slippage": exit_slip,
                "slippage": entry_slip + exit_slip,
                "pnl_before_slippage": pnl_gross + entry_slip + exit_slip,
                "holding_minutes": holding_minutes,
                "pnl_gross": pnl_gross,
                "pnl_net": pnl_net,
                "pnl": pnl_net,
                "return_pct": return_pct,
                "exit_reason": str(fill.get("exit_reason", "unknown")),
                "scan_day": lot["scan_day"],
                "trade_day": lot["trade_day"],
                "entry_order_id": lot["entry_order_id"],
                "entry_order_event_id": lot["entry_order_event_id"],
                "exit_order_id": order_id,
                "exit_order_event_id": event_id,
                "rule_version": lot["rule_version"],
            }
            trades.append(trade)
            trade_seq += 1

            if lot["remaining_qty"] <= 0:
                symbol_lots.pop(lot_idx)

        if remaining_exit > 0:
            violations.append({
                "type": "position_underflow",
                "reason": underflow_reason,
                "symbol": symbol,
                "setup_lot_id": target_lot_id,
                "exit_qty": qty,
                "remaining_unmatched_qty": remaining_exit,
                "remaining_unmatched_fee": remaining_exit_fee,
                "remaining_unmatched_slippage": remaining_exit_slippage,
                "fill": fill,
            })

    residual_lots = [lot for lots in open_lots.values() for lot in lots]
    return MatchingResult(
        trades=trades,
        violations=violations,
        num_open_lots_end=len(residual_lots),
        open_lots=residual_lots,
        num_fills=len(sorted_fills),
        num_closed_trades=len(trades),
    )
