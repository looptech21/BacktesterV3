"""Exit logic evaluation for LEAN algorithm.

Ported from BacktesterV2/execution/exit_engine.py.
Runs inside the LEAN Docker container alongside QM_MVP.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from backtester.analysis.sessions import regular_close_minute, us_equity_sessions
from backtester.models import OrderIntent


@dataclass(frozen=True)
class PositionSnapshot:
    experiment_id: str
    symbol: str
    qty_open: int
    entry_avg_price: float
    entry_day: date
    setup_type: str
    initial_stop: float
    dynamic_stop: float
    partial_done: bool
    scan_day: str
    trade_day: str
    trailing_ma_days: int


@dataclass(frozen=True)
class ExitPlan:
    reason: str
    signal_ts_utc: datetime
    qty: int


def _base_exit_intent(
    position: PositionSnapshot,
    signal_ts_utc: datetime,
    qty: int,
    reason: str,
    *,
    bar_step_minutes: int = 1,
) -> OrderIntent:
    return OrderIntent(
        experiment_id=position.experiment_id,
        symbol=position.symbol,
        side="SELL",
        order_type="MARKET",
        signal_ts_utc=signal_ts_utc,
        created_ts_utc=signal_ts_utc,
        earliest_exec_ts_utc=signal_ts_utc + timedelta(minutes=max(1, int(bar_step_minutes))),
        qty=max(0, int(qty)),
        metadata={
            "role": "exit",
            "setup_type": position.setup_type,
            "scan_day": position.scan_day,
            "trade_day": position.trade_day,
            "exit_reason": reason,
            "leakage_guard": "strict_t_plus_1",
        },
    )


def evaluate_intraday_stop(
    position: PositionSnapshot,
    bar: Any,
    now_utc: datetime,
    *,
    bar_step_minutes: int = 1,
) -> OrderIntent | None:
    if position.qty_open <= 0:
        return None
    low = float(getattr(bar, "Low", getattr(bar, "low", 0.0)))
    if low <= float(position.dynamic_stop):
        return _base_exit_intent(
            position=position,
            signal_ts_utc=now_utc,
            qty=position.qty_open,
            reason="intraday_stop",
            bar_step_minutes=bar_step_minutes,
        )
    return None


def _is_open_window(now_est: datetime) -> bool:
    return now_est.hour == 9 and 30 <= now_est.minute <= 35


def reached_two_r(entry: float, initial_stop: float, close: float) -> bool:
    """Only a completed regular close may arm protection for the following session."""
    price, stop, last = (Decimal(str(value)) for value in (entry, initial_stop, close))
    return price > stop > 0 and last >= price + 2 * (price - stop)


def evaluate_partial_exit(
    position: PositionSnapshot,
    now_est: datetime,
    config: Any,
    *,
    now_utc: datetime | None = None,
    close_window: bool | None = None,
    bar_step_minutes: int = 1,
    share_units: int = 1,
) -> OrderIntent | None:
    nominal = position.qty_open // share_units
    if nominal <= 1:
        return None
    if position.setup_type != "common_breakout" or not getattr(config, "partial_exit_enabled", True):
        return None
    if position.partial_done:
        return None

    partial_day = int(getattr(config, "partial_exit_day", 3))
    partial_fraction = float(getattr(config, "partial_exit_fraction", 0.3333))
    if len(us_equity_sessions(position.entry_day + timedelta(days=1), now_est.date())) < partial_day:
        return None

    partial_exit_time = str(getattr(config, "partial_exit_time", "any_bar"))
    if partial_exit_time == "open" and not _is_open_window(now_est):
        return None
    if partial_exit_time == "close_window":
        if close_window is None:
            remaining = regular_close_minute(now_est.date()) - now_est.hour * 60 - now_est.minute
            close_window = bar_step_minutes < remaining <= 2 * bar_step_minutes
        if not close_window:
            return None

    qty = min(nominal - 1, max(1, int(round(nominal * partial_fraction)))) * share_units
    # LEAN's Time can be a naive New York wall clock. Use its separate UTC
    # clock for all deadlines, including calls around a date or DST change.
    if now_utc is None:
        local = now_est if now_est.tzinfo else now_est.replace(tzinfo=ZoneInfo("America/New_York"))
        now_utc = local.astimezone(UTC)
    return _base_exit_intent(
        position=position,
        signal_ts_utc=now_utc,
        qty=qty,
        reason=f"partial_exit_day_{partial_day}",
        bar_step_minutes=bar_step_minutes,
    )


def regular_close_utc(day: date) -> datetime:
    local = datetime.combine(day, datetime.min.time(), tzinfo=ZoneInfo("America/New_York"))
    return (local + timedelta(minutes=regular_close_minute(day))).astimezone(UTC)


def evaluate_daily_ma_exit(
    position: PositionSnapshot,
    daily_df: pd.DataFrame,
    scan_day: date,
    *,
    ma_exit_execution: str = "next_open",
    trailing_switch_mode: str = "always",
    available_at: datetime | None = None,
) -> ExitPlan | None:
    if position.qty_open <= 0:
        return None

    ma_days = max(2, int(position.trailing_ma_days))
    if daily_df.empty or len(daily_df) < ma_days:
        return None

    df = daily_df.copy()
    trading_days = pd.to_datetime(df["trading_day"]).dt.date
    df = df.loc[trading_days <= scan_day].copy()
    if len(df) < ma_days:
        return None

    close = pd.to_numeric(df["close"].tail(ma_days), errors="coerce")
    if close.isna().any():
        return None
    prices = [Decimal(str(value)) for value in close]
    if not all(price.is_finite() for price in prices):
        return None
    # Compare sums so neither strict threshold depends on float rounding.
    total = sum(prices)

    if trailing_switch_mode == "ma_above_initial_stop" and total <= Decimal(str(position.initial_stop)) * ma_days:
        return None

    if prices[-1] * ma_days < total:
        if ma_exit_execution != "next_open":
            raise ValueError("Unsupported daily exit timing")
        signal_ts_utc = available_at or regular_close_utc(scan_day)
        reason = "daily_ma_exit"
        return ExitPlan(reason=reason, signal_ts_utc=signal_ts_utc, qty=position.qty_open)
    return None
