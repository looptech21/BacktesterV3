"""LEAN Python algorithm orchestrator for BacktesterV3.

Ported from BacktesterV2/algorithms/QM_MVP.py with V3 import paths.

This module intentionally keeps strategy rules configurable and modular:
- Daily scan uses data up to D-1 only.
- Intraday execution enforces strict t+1 order queue semantics.
- Setup details are delegated to adapters in `engine/strategies/`.
"""

from __future__ import annotations

import builtins
import json
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote
from zoneinfo import ZoneInfo

import pandas as pd

from backtester.analysis.market_data import history_dates
from backtester.analysis.sessions import us_equity_sessions
from backtester.config import RunConfig
from backtester.engine.algorithm.execution import install_cost_models, order_status, snapshot_event, utc_iso
from backtester.engine.algorithm.exit_engine import (
    PositionSnapshot,
    evaluate_daily_ma_exit,
    evaluate_intraday_stop,
    evaluate_partial_exit,
    reached_two_r,
    regular_close_utc,
)
from backtester.engine.algorithm.order_queue import OrderQueue
from backtester.engine.algorithm.policies import calc_position_size, cap_qty_by_margin, limit_entry
from backtester.engine.historical import listing_at, share_factor
from backtester.engine.strategies.common_breakout import CommonBreakoutAdapter, CommonBreakoutParams
from backtester.engine.strategies.episodic_pivot import EpisodicPivotAdapter, EpisodicPivotParams, opening_gap_pct
from backtester.models import DailyScanContext, OrderIntent, SetupIntent, SetupSignal

ORDER_TAG_PREFIX = "b3v1|"

try:
    from AlgorithmImports import *  # type: ignore  # noqa: F403
except ModuleNotFoundError:  # pragma: no cover
    for lean_path in ("/Lean/Launcher/bin/Debug", "/Lean/Launcher/bin/Release"):
        if Path(lean_path, "AlgorithmImports.py").exists() and lean_path not in sys.path:
            sys.path.insert(0, lean_path)

    try:
        from AlgorithmImports import *  # type: ignore  # noqa: F403
    except ModuleNotFoundError:

        class QCAlgorithm:  # type: ignore
            pass

        class Resolution:  # type: ignore
            Minute = "Minute"


@dataclass
class IntradayState:
    day: date
    orh_window_minutes: int
    open_range_high: float | None = None
    running_day_low: float | None = None
    open_range_end_est: datetime | None = None
    orh_ready: bool = False
    observed_minutes: int = 0
    last_close: float | None = None
    last_end: datetime | None = None
    blocked_reason: str = ""

    def confirmed_trigger(
        self, end: datetime, minutes: int, high: float, low: float, close: float, intent
    ) -> float | None:
        previous, last_end = self.last_close, self.last_end
        self.last_close, self.last_end = close, end
        trigger = self.observe(end, minutes, high, low)
        if trigger is None:
            return None
        if intent.metadata.get("breakout_level_mode", "opening") != "opening":
            if intent.breakout_level is None:
                return None
            trigger = max(trigger, intent.breakout_level)
        if (close if intent.metadata.get("confirm_close") else high) <= trigger:
            return None
        if intent.metadata.get("require_fresh_cross") and (
            previous is None or previous > trigger or last_end != end - timedelta(minutes=minutes)
        ):
            return None
        return trigger

    def observe(self, end: datetime, minutes: int, high: float, low: float) -> float | None:
        """Observe closed bars only, keeping the range fixed after the opening window."""
        deadline = self.open_range_end_est
        if deadline is None or end - timedelta(minutes=minutes) < deadline - timedelta(minutes=self.orh_window_minutes):
            return None
        self.running_day_low = low if self.running_day_low is None else min(self.running_day_low, low)
        if end <= deadline:
            self.open_range_high = high if self.open_range_high is None else max(self.open_range_high, high)
            self.observed_minutes += minutes
            self.orh_ready = end == deadline and self.observed_minutes == self.orh_window_minutes
            return None
        if self.orh_ready and self.open_range_high is not None and high > self.open_range_high:
            return self.open_range_high
        return None


@dataclass
class PositionState:
    setup_lot_id: str
    symbol: str
    qty_open: int
    entry_avg_price: float
    entry_day: date
    setup_type: str
    entry_stage: int
    stop_mode: str
    initial_stop: float
    dynamic_stop: float
    partial_done: bool
    scan_day: str
    trade_day: str
    trailing_ma_days: int
    last_entry_signal_ts_utc: str
    last_exit_signal_day: date | None = None
    rule_version: str = ""
    breakeven_armed_on: date | None = None


def _ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except builtins.Exception:
        return None


def _parse_date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value)).date()
    except builtins.Exception:
        return None


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except builtins.Exception:
        return default


def build_trade_records_from_fills(fill_events: list[dict[str, Any]], experiment_id: str) -> list[dict[str, Any]]:
    fills_sorted = sorted(
        fill_events,
        key=lambda item: (
            str(item.get("fill_ts_utc", "")),
            int(item.get("order_id", 0)),
            str(item.get("symbol", "")),
        ),
    )

    trades: list[dict[str, Any]] = []
    seq = 1
    for fill in fills_sorted:
        if str(fill.get("role", "")).lower() != "entry":
            continue
        signal_ts = str(fill.get("signal_ts_utc", ""))
        fill_ts = str(fill.get("fill_ts_utc", ""))
        signal_dt = _ts(signal_ts)
        fill_dt = _ts(fill_ts)
        leakage_guard_pass = bool(signal_dt and fill_dt and fill_dt > signal_dt)

        trades.append(
            {
                "trade_id": f"E{seq:08d}",
                "experiment_id": experiment_id,
                "order_id": int(fill.get("order_id", 0)),
                "symbol": str(fill.get("symbol", "")),
                "setup_type": str(fill.get("setup_type", "unknown")),
                "setup_lot_id": str(fill.get("setup_lot_id", "")),
                "entry_stage": int(fill.get("entry_stage", 0) or 0),
                "stop_mode": str(fill.get("stop_mode", "")),
                "entry_qty": int(fill.get("qty", 0)),
                "entry_signal_ts_utc": signal_ts,
                "entry_fill_ts_utc": fill_ts,
                "entry_price": _safe_float(fill.get("fill_price", 0.0)),
                "exit_fill_ts_utc": None,
                "exit_price": None,
                "exit_qty": None,
                "pnl": 0.0,
                "pnl_net": 0.0,
                "scan_day": str(fill.get("scan_day", "")),
                "trade_day": str(fill.get("trade_day", "")),
                "leakage_guard": "strict_t_plus_1",
                "leakage_guard_pass": leakage_guard_pass,
            }
        )
        seq += 1
    return trades


class QM_MVP(QCAlgorithm):
    def Initialize(self) -> None:  # noqa: N802
        config_json = self.GetParameter("config-json") if hasattr(self, "GetParameter") else ""
        if config_json:
            self.run_config = RunConfig.model_validate(json.loads(config_json))
        else:
            raise RuntimeError("config-json parameter is required")

        tickers_param = self.GetParameter("tickers") if hasattr(self, "GetParameter") else ""
        self.tickers = [t.strip() for t in tickers_param.split(",") if t.strip()] if tickers_param else []

        self.runtime_experiment_id = (
            self.GetParameter("experiment-id") if hasattr(self, "GetParameter") else ""
        ) or "lean_runtime"

        self.SetStartDate(
            self.run_config.period.start_date.year,
            self.run_config.period.start_date.month,
            self.run_config.period.start_date.day,
        )
        self.SetEndDate(
            self.run_config.period.end_date.year,
            self.run_config.period.end_date.month,
            self.run_config.period.end_date.day,
        )
        self.SetCash(self.run_config.execution.initial_cash)

        self._bar_step_minutes = self._resolve_bar_step_minutes()
        self._order_session_scope = str(self.run_config.execution.order_session_scope or "rth_only")
        self._exit_session_scope = str(self.run_config.execution.exit_session_scope or "rth_only")
        self._rth_start_minute = self._parse_hhmm_to_minute(self.run_config.data.rth_start, default=570)
        self._rth_end_minute = self._parse_hhmm_to_minute(self.run_config.data.rth_end, default=960)

        self.symbol_map: dict[str, Any] = {}
        preflight = json.loads(Path("/Lean/Results/data_quality.json").read_bytes())["preflight"]
        self.listing_history = preflight.get("listings")
        self.nominal_closes = {s: item["nominal_closes"] for s, item in preflight["symbols"].items()}
        self.unit_changes = {
            ticker: item["splits"] for ticker, item in preflight["symbols"].items() if item.get("adjusted_units")
        }
        self.slippage_by_order: dict[int, float] = {}
        for ticker in self.tickers:
            security = self.AddEquity(
                ticker,
                Resolution.Minute,
                fillForward=False,
                extendedMarketHours=self.run_config.data.lean_feed_scope == "full",
            )
            install_cost_models(
                security,
                self.run_config.execution,
                self.slippage_by_order,
                lambda symbol=ticker: self._share_units(symbol, self.Time.date()),
            )
            self.symbol_map[ticker] = security.Symbol

        cb_raw = self.run_config.setups.common_breakout.model_dump()
        cb_kwargs = {k: cb_raw[k] for k in CommonBreakoutParams.__dataclass_fields__ if k in cb_raw}
        self.common_adapter = CommonBreakoutAdapter(CommonBreakoutParams(**cb_kwargs))
        if cb_raw["formation_profile"] != "legacy":
            # Only intersect these flags with completed sessions ending at the scan close.
            self.incomplete_sessions = {
                ticker: {
                    date.fromisoformat(row["date"]) for row in item["days"]
                    if row["unresolved_minutes"] or row["halt_conflicts"] or not row["regular_bars"]
                }
                for ticker, item in preflight["symbols"].items()
            }

        ep_raw = self.run_config.setups.episodic_pivot.model_dump()
        self.collect_opening_history = ep_raw["enabled"] and ep_raw["opening_volume_basis"] == "same_window"
        ep_kwargs = {k: ep_raw[k] for k in EpisodicPivotParams.__dataclass_fields__ if k in ep_raw}
        self.ep_adapter = EpisodicPivotAdapter(EpisodicPivotParams(**ep_kwargs))

        self.daily_history: dict[str, pd.DataFrame] = {
            t: pd.DataFrame(
                columns=[
                    "ticker", "trading_day", "open", "high", "low", "close", "volume", "opening_volume", "nominal_close"
                ]
            )
            for t in self.tickers
        }
        self.pending_intents_by_day: dict[date, list[SetupIntent]] = {}
        self._sorted_intents_by_day: dict[date, list[SetupIntent]] = {}
        self.intraday_state: dict[str, IntradayState] = {}
        self.pending_symbols: set[str] = set()

        self.positions_by_lot: dict[str, PositionState] = {}
        self.stopped_entries: dict[tuple[str, str], tuple[date, str, str]] = {}
        self.pending_exit_qty_by_lot: dict[str, int] = {}
        self.submitted_lot_ids: set[str] = set()
        self.reserved_entry_lots: set[str] = set()
        self.blocked_lot_ids_today: set[str] = set()
        self.opening_context_by_ticker: dict[str, dict[str, Any]] = {}
        self.setup_trace_events: list[dict[str, Any]] = []

        self.order_queue = OrderQueue()
        self.order_meta: dict[int, dict[str, Any]] = {}
        self.order_intents: dict[int, dict[str, Any]] = {}
        self.order_events: list[dict[str, Any]] = []
        self._early_callbacks: list[dict[str, Any]] | None = None
        self.fill_events: list[dict[str, Any]] = []
        self.current_day: date | None = None

        self.runtime_debug: dict[str, Any] = {
            "daily_bars": 0,
            "setups_generated": 0,
            "intents_created": 0,
            "order_intents_enqueued": 0,
            "orders_submitted": 0,
            "orders_rejected": 0,
            "orders_canceled": 0,
            "entry_at_or_below_stop": 0,
            "entry_orders_enqueued": 0,
            "exit_orders_enqueued": 0,
            "entry_fills": 0,
            "exit_fills": 0,
            "ma_exit_signals": 0,
            "intraday_stop_signals": 0,
            "partial_exit_signals": 0,
            "forced_flatten_signals": 0,
            "position_underflow_blocked": 0,
            "entry_qty_requested_total": 0,
            "entry_qty_submitted_total": 0,
            "entry_qty_downsized_events": 0,
            "entry_blocked_no_margin": 0,
            "entry_blocked_stop_data_missing": 0,
            "entry_blocked_stop_cap": 0,
            "entry_warn_stop_cap": 0,
            "entry_blocked_ep_gate": 0,
            "config_common_breakout_enabled": int(self.run_config.setups.common_breakout.enabled),
            "config_episodic_pivot_enabled": int(self.run_config.setups.episodic_pivot.enabled),
            "precomputed_indicator_symbols_loaded": 0,
            "precomputed_indicator_rows_loaded": 0,
            "precomputed_indicator_hits": 0,
            "precomputed_indicator_misses": 0,
            "precomputed_indicator_load_errors": 0,
            "precomputed_premarket_symbols_loaded": 0,
            "precomputed_premarket_rows_loaded": 0,
            "precomputed_premarket_hits": 0,
            "precomputed_premarket_misses": 0,
            "precomputed_premarket_load_errors": 0,
            "ep_gate_precomputed_pass": 0,
            "ep_gate_precomputed_fail": 0,
            "ep_gate_proxy_fallback_pass": 0,
            "ep_gate_proxy_fallback_fail": 0,
        }

        self.precomputed_daily_indicators: dict[str, dict[date, dict[str, float]]] = {}
        self.precomputed_premarket_features: dict[str, dict[date, dict[str, float]]] = {}
        self._init_precomputed_sources()

        if self.run_config.use_warmup:
            self._seed_history(preflight["history"])

        for ticker, symbol in self.symbol_map.items():
            self.Consolidate(symbol, Resolution.Daily, self._make_daily_handler(ticker))

    def _share_units(self, ticker: str, day: date) -> int:
        factor = share_factor(getattr(self, "unit_changes", {}).get(ticker, []), day)
        if factor != int(factor) or factor < 1:
            raise ValueError(f"{ticker}: unsupported fractional share units on {day}")
        return int(factor)

    def _seed_history(self, history: dict[str, list[dict]]) -> None:
        """Only D-1 creates candidates. LEAN itself starts with cash on the evaluation date."""
        first = us_equity_sessions(self.run_config.period.start_date, self.run_config.period.end_date)[0]
        self.runtime_debug["warmup_sessions"] = {}
        for ticker in self.tickers:
            frame = self.daily_history[ticker]
            previous = None
            for row in history[ticker]:
                day = date.fromisoformat(row["trading_day"])
                if day >= self.run_config.period.start_date or (previous and day <= previous):
                    raise ValueError(f"{ticker}: invalid warm-up dates")
                frame.loc[len(frame)] = {**row, "ticker": ticker, "trading_day": day}
                previous = day
            self.runtime_debug["warmup_sessions"][ticker] = len(frame)
            if previous and self._next_trading_day(previous) == first:
                self._scan_daily_history(ticker, previous, frame, regular_close_utc(previous))

    def _make_daily_handler(self, ticker: str):
        def _handler(*args: Any) -> None:
            bar = args[-1] if args else None
            if bar is None:
                return
            self._on_daily_bar(ticker, bar)

        return _handler

    def _next_trading_day(self, day: date) -> date:
        return us_equity_sessions(day + timedelta(days=1), day + timedelta(days=14))[0]

    def _session_end(self, now_est: datetime) -> int:
        day = now_est.date()
        if getattr(self, "_close_day", None) != day:
            # Query LEAN's exchange calendar. The fallback covers fixture dates without a broker.
            early = (day.month, day.day) in {(7, 3), (12, 24)} or (
                day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29
            )
            end = 780 if early else 960
            if getattr(self, "symbol_map", None) and hasattr(self, "Securities"):
                symbol = next(iter(self.symbol_map.values()))
                hours = self.Securities[symbol].Exchange.Hours
                close = hours.GetNextMarketClose(datetime.combine(day, datetime.min.time()), False)
                end = close.hour * 60 + close.minute if close.date() == day else 0
            self._close_day, self._close_minute = day, min(getattr(self, "_rth_end_minute", 960), end)
        return self._close_minute

    @staticmethod
    def _parse_hhmm_to_minute(value: str, *, default: int) -> int:
        try:
            parts = str(value or "").split(":")
            hour = int(parts[0])
            minute = int(parts[1])
            parsed = hour * 60 + minute
            return parsed if 0 <= parsed <= 24 * 60 else default
        except builtins.Exception:
            return default

    def _resolve_bar_step_minutes(self) -> int:
        markers = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "60m": 60}
        root = Path(str(self.run_config.data.parquet_root).lower())

        # Strict new layout only: .../bars/<timeframe>
        name = root.name.removeprefix("bars_")
        if name in markers:
            return markers[name]

        return 1

    def _is_rth_time(self, now_est: datetime, *, include_end: bool = False) -> bool:
        minute_of_day = now_est.hour * 60 + now_est.minute
        if include_end:
            return self._rth_start_minute <= minute_of_day <= self._session_end(now_est)
        return self._rth_start_minute <= minute_of_day < self._session_end(now_est)

    def _is_regular_bar(self, end: datetime, *, include_end: bool = True) -> bool:
        return self._is_rth_time(end, include_end=include_end) and (
            end.hour * 60 + end.minute >= self._rth_start_minute + self._bar_step_minutes
        )

    def _intent_delay(self) -> timedelta:
        return timedelta(minutes=max(1, int(self._bar_step_minutes)))

    def _dataset_root_from_parquet_root(self) -> Path | None:
        root = Path(self.run_config.data.parquet_root)
        if root.name in {"1m", "5m", "15m", "1h", "1d"} and root.parent.name == "bars":
            return root.parent.parent
        if root.name == "bars":
            return root.parent
        return None

    @staticmethod
    def _year_range(start_year: int, end_year: int) -> list[int]:
        if end_year < start_year:
            return []
        return list(range(int(start_year), int(end_year) + 1))

    @staticmethod
    def _normalize_indicator_payload(row: pd.Series) -> dict[str, float]:
        payload: dict[str, float] = {}
        for column, raw in row.items():
            if column == "session_date":
                continue
            try:
                value = float(raw)
            except builtins.Exception:
                continue
            if pd.isna(value):
                continue
            payload[str(column)] = value
        return payload

    def _init_precomputed_sources(self) -> None:
        run_config = getattr(self, "run_config", None)
        if run_config is None:
            self._precomputed_years = []
            dataset_root = None
        else:
            self._precomputed_years = self._year_range(
                run_config.period.start_date.year, run_config.period.end_date.year
            )
            dataset_root = self._dataset_root_from_parquet_root()
        self._indicators_root = dataset_root / "indicators_daily" if dataset_root is not None else None
        self._premarket_root = dataset_root / "features_premarket" if dataset_root is not None else None
        self._precomputed_indicator_loaded_symbols: set[str] = set()
        self._precomputed_premarket_loaded_symbols: set[str] = set()

    def _ensure_precomputed_sources(self) -> None:
        if not hasattr(self, "_precomputed_years"):
            self._init_precomputed_sources()

    def _load_precomputed_symbol_frames(self, root: Path | None, symbol: str, *, error_key: str) -> pd.DataFrame | None:
        self._ensure_precomputed_sources()
        if root is None or not root.exists():
            return None

        symbol_dir = root / f"symbol={symbol}"
        if not symbol_dir.exists():
            return None

        frames: list[pd.DataFrame] = []
        for year in self._precomputed_years:
            file_path = symbol_dir / f"year={year}.parquet"
            if not file_path.exists():
                continue
            try:
                frame = pd.read_parquet(file_path)
            except builtins.Exception:
                self.runtime_debug[error_key] = int(self.runtime_debug.get(error_key, 0)) + 1
                continue
            if frame.empty or "session_date" not in frame.columns:
                continue
            frame = frame.copy()
            frame["session_date"] = pd.to_datetime(frame["session_date"], errors="coerce").dt.date
            frame = frame.dropna(subset=["session_date"])
            if frame.empty:
                continue
            frames.append(frame)

        if not frames:
            return None

        merged = pd.concat(frames, ignore_index=True)
        return merged.sort_values("session_date").drop_duplicates(subset=["session_date"], keep="last")

    def _ensure_precomputed_indicator_symbol_loaded(self, symbol: str) -> None:
        self._ensure_precomputed_sources()
        if symbol in self._precomputed_indicator_loaded_symbols:
            return
        self._precomputed_indicator_loaded_symbols.add(symbol)

        merged = self._load_precomputed_symbol_frames(
            self._indicators_root,
            symbol,
            error_key="precomputed_indicator_load_errors",
        )
        if merged is None:
            return

        by_day: dict[date, dict[str, float]] = {}
        for _, row in merged.iterrows():
            session_day = row.get("session_date")
            if session_day is None:
                continue
            payload = self._normalize_indicator_payload(row)
            if payload:
                by_day[session_day] = payload

        if not by_day:
            return

        self.precomputed_daily_indicators[symbol] = by_day
        self.runtime_debug["precomputed_indicator_symbols_loaded"] = len(self.precomputed_daily_indicators)
        self.runtime_debug["precomputed_indicator_rows_loaded"] = int(
            self.runtime_debug.get("precomputed_indicator_rows_loaded", 0)
        ) + len(by_day)

    def _ensure_precomputed_premarket_symbol_loaded(self, symbol: str) -> None:
        self._ensure_precomputed_sources()
        if symbol in self._precomputed_premarket_loaded_symbols:
            return
        self._precomputed_premarket_loaded_symbols.add(symbol)

        merged = self._load_precomputed_symbol_frames(
            self._premarket_root,
            symbol,
            error_key="precomputed_premarket_load_errors",
        )
        if merged is None:
            return

        by_day: dict[date, dict[str, float]] = {}
        for _, row in merged.iterrows():
            session_day = row.get("session_date")
            if session_day is None:
                continue
            payload = self._normalize_indicator_payload(row)
            if payload:
                by_day[session_day] = payload

        if not by_day:
            return

        self.precomputed_premarket_features[symbol] = by_day
        self.runtime_debug["precomputed_premarket_symbols_loaded"] = len(self.precomputed_premarket_features)
        self.runtime_debug["precomputed_premarket_rows_loaded"] = int(
            self.runtime_debug.get("precomputed_premarket_rows_loaded", 0)
        ) + len(by_day)

    def _load_precomputed_daily_indicators(self) -> None:
        self._init_precomputed_sources()
        self.precomputed_daily_indicators = {}
        self.runtime_debug["precomputed_indicator_symbols_loaded"] = 0
        self.runtime_debug["precomputed_indicator_rows_loaded"] = 0
        for ticker in self.tickers:
            self._ensure_precomputed_indicator_symbol_loaded(str(ticker).upper())

    def _precomputed_indicator_row(self, ticker: str, day: date) -> dict[str, float] | None:
        symbol = str(ticker).upper()
        self._ensure_precomputed_indicator_symbol_loaded(symbol)
        by_day = self.precomputed_daily_indicators.get(symbol)
        if not by_day:
            self.runtime_debug["precomputed_indicator_misses"] = (
                int(self.runtime_debug.get("precomputed_indicator_misses", 0)) + 1
            )
            return None
        payload = by_day.get(day)
        if payload is None:
            self.runtime_debug["precomputed_indicator_misses"] = (
                int(self.runtime_debug.get("precomputed_indicator_misses", 0)) + 1
            )
            return None
        self.runtime_debug["precomputed_indicator_hits"] = (
            int(self.runtime_debug.get("precomputed_indicator_hits", 0)) + 1
        )
        return payload

    def _load_precomputed_premarket_features(self) -> None:
        self._init_precomputed_sources()
        self.precomputed_premarket_features = {}
        self.runtime_debug["precomputed_premarket_symbols_loaded"] = 0
        self.runtime_debug["precomputed_premarket_rows_loaded"] = 0
        for ticker in self.tickers:
            self._ensure_precomputed_premarket_symbol_loaded(str(ticker).upper())

    def _precomputed_premarket_row(self, ticker: str, day: date) -> dict[str, float] | None:
        symbol = str(ticker).upper()
        self._ensure_precomputed_premarket_symbol_loaded(symbol)
        by_day = self.precomputed_premarket_features.get(symbol)
        if not by_day:
            self.runtime_debug["precomputed_premarket_misses"] = (
                int(self.runtime_debug.get("precomputed_premarket_misses", 0)) + 1
            )
            return None
        payload = by_day.get(day)
        if payload is None:
            self.runtime_debug["precomputed_premarket_misses"] = (
                int(self.runtime_debug.get("precomputed_premarket_misses", 0)) + 1
            )
            return None
        self.runtime_debug["precomputed_premarket_hits"] = (
            int(self.runtime_debug.get("precomputed_premarket_hits", 0)) + 1
        )
        return payload

    def _next_rth_open_utc(self, now_est: datetime) -> datetime:

        start_hour = self._rth_start_minute // 60
        start_minute = self._rth_start_minute % 60
        minute_of_day = now_est.hour * 60 + now_est.minute

        if minute_of_day < self._rth_start_minute + getattr(self, "_bar_step_minutes", 1):
            target_day = now_est.date()
        else:
            target_day = self._next_trading_day(now_est.date())

        try:
            sample_symbol = next(iter(self.symbol_map.values()))
            exchange_hours = self.Securities[sample_symbol].Exchange.Hours
            while not exchange_hours.IsDateOpen(target_day):
                target_day += timedelta(days=1)
        except builtins.Exception:
            pass

        open_est = datetime.combine(target_day, datetime.min.time(), tzinfo=ZoneInfo("America/New_York")).replace(
            hour=start_hour,
            minute=start_minute,
            second=0,
            microsecond=0,
        )
        return open_est.astimezone(UTC)

    @staticmethod
    def _normalize_stop_mode(mode: str) -> str:
        raw = str(mode or "running_lod").strip().lower()
        if raw == "running_lod":
            return "running_lod_at_entry"
        return raw

    @staticmethod
    def _intent_sort_key(item: SetupIntent) -> tuple[str, bool, str, int, str]:
        return (
            item.symbol,
            bool(item.metadata.get("reentry_of")),
            item.setup_type,
            int(item.metadata.get("entry_stage", 0) or 0),
            str(item.metadata.get("setup_lot_id", "")),
        )

    def _entry_ladder_for_setup(self, setup_type: str) -> list[int]:
        if setup_type == "common_breakout":
            ladder = list(getattr(self.run_config.setups.common_breakout, "entry_ladder_minutes", [1, 5, 60]))
            fallback = int(self.run_config.setups.common_breakout.orh_window_minutes)
        else:
            ladder = list(getattr(self.run_config.setups.episodic_pivot, "entry_ladder_minutes", [1, 5, 60]))
            fallback = int(self.run_config.setups.episodic_pivot.orh_window_minutes)
        out: list[int] = []
        for item in ladder:
            minute = int(item)
            if minute > 0 and minute not in out:
                out.append(minute)
        if not out:
            out = [max(1, fallback)]
        return out

    def _stop_mode_for_setup(self, setup_type: str) -> str:
        if setup_type == "common_breakout":
            mode = getattr(self.run_config.setups.common_breakout, "stop_mode", "running_lod")
        else:
            mode = getattr(self.run_config.setups.episodic_pivot, "stop_mode", "running_lod")
        return self._normalize_stop_mode(str(mode))

    def _stop_cap_mode_for_setup(self, setup_type: str) -> str:
        if setup_type == "common_breakout":
            value = getattr(self.run_config.setups.common_breakout, "stop_cap_mode", "hard")
        else:
            value = getattr(self.run_config.setups.episodic_pivot, "stop_cap_mode", "hard")
        mode = str(value or "hard").strip().lower()
        if mode not in {"hard", "warn", "off"}:
            return "hard"
        return mode

    def _cap_params_for_setup(self, setup_type: str) -> tuple[int, int, float]:
        if setup_type == "common_breakout":
            cfg = self.run_config.setups.common_breakout
        else:
            cfg = self.run_config.setups.episodic_pivot
        return int(cfg.atr_period), int(cfg.adr_period), float(cfg.max_stop_multiple)

    def _trace_setup_event(self, event_type: str, **payload: Any) -> None:
        event = {
            "event_type": event_type,
            "event_seq": len(self.setup_trace_events) + 1,
            "event_ts_utc": str(getattr(self, "UtcTime", datetime.now(UTC))),
            "event_ts_est": str(getattr(self, "Time", datetime.now(UTC))),
        }
        event.update(payload)
        self.setup_trace_events.append(event)

    def _lots_for_symbol(self, ticker: str) -> list[tuple[str, PositionState]]:
        out: list[tuple[str, PositionState]] = []
        for lot_id, pos in self.positions_by_lot.items():
            if pos.symbol == ticker and pos.qty_open > 0:
                out.append((lot_id, pos))
        return out

    def _get_previous_day_row(self, ticker: str, today: date) -> pd.Series | None:
        hist = self.daily_history.get(ticker)
        if hist is None or hist.empty:
            return None
        df = hist.copy()
        days = pd.to_datetime(df["trading_day"]).dt.date
        prev = df.loc[days < today]
        if prev.empty:
            return None
        return prev.iloc[-1]

    def _daily_history_before(self, ticker: str, today: date) -> pd.DataFrame:
        hist = self.daily_history.get(ticker)
        if hist is None or hist.empty:
            return pd.DataFrame(columns=["trading_day", "open", "high", "low", "close", "volume"])
        df = hist.sort_values("trading_day").copy()
        days = pd.to_datetime(df["trading_day"]).dt.date
        return df.loc[days < today].copy()

    def _universe_filter_settings(self) -> dict[str, Any]:
        filters = getattr(self.run_config.universe, "filters", None)
        if hasattr(filters, "model_dump"):
            return filters.model_dump(mode="python")
        return filters if isinstance(filters, dict) else {}

    def _evaluate_universe_filters(
        self,
        *,
        ticker: str,
        day: date,
        signal_day: date,
        hist: pd.DataFrame,
        close_value: float,
    ) -> tuple[bool, str | None, dict[str, Any]]:
        if day >= signal_day:
            raise ValueError("Eligibility requires a completed prior session")
        if not hist.empty:
            hist = hist.loc[pd.to_datetime(hist["trading_day"]).dt.date <= day]
        filters = self._universe_filter_settings()
        if not filters:
            return True, None, {}

        min_price = filters.get("min_price")
        max_price = filters.get("max_price")
        min_adv = filters.get("min_avg_dollar_vol_20")
        factor = share_factor(getattr(self, "unit_changes", {}).get(ticker, []), day)
        adjusted_close = close_value
        if "nominal_close" in hist and not hist.empty:
            last = hist.iloc[-1]
            if pd.Timestamp(last.trading_day).date() != day or pd.isna(last.nominal_close):
                return False, "UNIVERSE_NOMINAL_CLOSE_MISSING", {"scan_day": str(day)}
            close_value = float(last.nominal_close)
        else:
            # Legacy in-memory histories have no source-price column.
            close_value = float(Fraction(str(close_value)) * Fraction(str(factor)))

        evidence: dict[str, Any] = {
            "symbol": ticker,
            "scan_day": str(day),
            "trade_day": str(signal_day),
            "close": close_value,
            "feed_close": adjusted_close,
            "share_factor": factor,
            "listing_status": "unverified",
        }
        if getattr(self, "listing_history", None) is not None:
            # Tomorrow's status is usable only if the change was public at this scan's close.
            record = listing_at(self.listing_history.get(ticker, []), signal_day, regular_close_utc(day))
            if record is None:
                return False, "UNIVERSE_LISTING_UNKNOWN", evidence
            evidence["listing_status"] = record["status"]
            evidence["listing_effective_date"] = record["effective_date"]
            evidence["listing_known_at"] = record["known_at_utc"]
            if record["status"] == "delisted":
                return False, "UNIVERSE_DELISTED", evidence
            if record["status"] == "otc" and filters.get("exclude_otc", True):
                return False, "UNIVERSE_OTC", evidence

        if min_price not in (None, ""):
            min_price_v = _safe_float(min_price, 0.0)
            evidence["min_price"] = min_price_v
            if close_value < min_price_v:
                return False, "UNIVERSE_MIN_PRICE_UNDER", evidence

        if max_price not in (None, ""):
            max_price_v = _safe_float(max_price, 0.0)
            evidence["max_price"] = max_price_v
            if close_value > max_price_v:
                return False, "UNIVERSE_MAX_PRICE_OVER", evidence

        if min_adv not in (None, ""):
            min_adv_v = _safe_float(min_adv, 0.0)
            evidence["min_avg_dollar_vol_20"] = min_adv_v
            tail = hist.tail(20) if not hist.empty else pd.DataFrame()
            if tail.empty:
                return False, "UNIVERSE_ADV20_MISSING", evidence
            close_series = pd.to_numeric(tail.get("close"), errors="coerce")
            vol_series = pd.to_numeric(tail.get("volume"), errors="coerce")
            adv20 = float((close_series * vol_series).dropna().mean()) if not close_series.empty else 0.0
            evidence["adv20_dollar_vol"] = adv20
            if adv20 < min_adv_v:
                return False, "UNIVERSE_ADV20_UNDER_MIN", evidence

        min_adr_pct = filters.get("min_adr_pct")
        if min_adr_pct not in (None, ""):
            min_adr_pct_v = _safe_float(min_adr_pct, 0.0)
            evidence["min_adr_pct"] = min_adr_pct_v
            tail = hist.tail(21) if not hist.empty else pd.DataFrame()
            if tail.empty:
                return False, "UNIVERSE_ADR_MISSING", evidence
            high_s = pd.to_numeric(tail.get("high"), errors="coerce")
            low_s = pd.to_numeric(tail.get("low"), errors="coerce")
            close_s = pd.to_numeric(tail.get("close"), errors="coerce")
            valid = close_s.dropna()
            if valid.empty or (valid == 0).all():
                return False, "UNIVERSE_ADR_MISSING", evidence
            adr_pct = float(((high_s - low_s) / close_s).dropna().mean() * 100.0)
            evidence["adr_pct"] = adr_pct
            if adr_pct < min_adr_pct_v:
                return False, "UNIVERSE_ADR_UNDER_MIN", evidence

        if bool(filters.get("exclude_otc", True)):
            evidence["exclude_otc"] = True
            evidence["exclude_otc_enforced"] = getattr(self, "listing_history", None) is not None

        return True, None, evidence

    def _compute_adr_dollar(self, ticker: str, today: date, period: int) -> Fraction | None:
        hist = self._daily_history_before(ticker, today)
        if hist.empty:
            return None
        tail = hist.tail(max(1, int(period)))[["high", "low"]].apply(pd.to_numeric, errors="coerce").dropna()
        if tail.empty:
            return None
        widths = (Fraction(str(high)) - Fraction(str(low)) for high, low in tail.itertuples(index=False, name=None))
        value = sum(widths) / len(tail)
        return value if value > 0 else None

    def _compute_atr_dollar(self, ticker: str, today: date, period: int) -> Fraction | None:
        hist = self._daily_history_before(ticker, today)
        if len(hist) < 2:
            return None
        highs = pd.to_numeric(hist["high"], errors="coerce")
        lows = pd.to_numeric(hist["low"], errors="coerce")
        closes = pd.to_numeric(hist["close"], errors="coerce")
        trs: list[Fraction] = []
        prev_close: Fraction | None = None
        for high, low, close in zip(highs, lows, closes, strict=True):
            if not pd.notna(high) or not pd.notna(low) or not pd.notna(close):
                prev_close = Fraction(str(close)) if pd.notna(close) else prev_close
                continue
            high_f = Fraction(str(high))
            low_f = Fraction(str(low))
            if prev_close is None:
                tr = high_f - low_f
            else:
                tr = max(high_f - low_f, abs(high_f - prev_close), abs(low_f - prev_close))
            # A flat but traded session still occupies a day in the ATR window.
            trs.append(tr)
            prev_close = Fraction(str(close))
        if not trs:
            return None
        window = trs[-max(1, int(period)) :]
        value = sum(window) / len(window)
        return value if value > 0 else None

    def _adv20_volume(self, ticker: str, today: date) -> float | None:
        hist = self._daily_history_before(ticker, today)
        if hist.empty:
            return None
        vol = pd.to_numeric(hist["volume"], errors="coerce").tail(20)
        if vol.empty:
            return None
        value = float(vol.mean())
        return value if value > 0 else None

    def _update_opening_context(self, ticker: str, bar: Any, now_est: datetime) -> dict[str, Any]:
        today = now_est.date()
        ctx = self.opening_context_by_ticker.get(ticker)
        if not ctx or ctx.get("day") != today:
            session_open = now_est.replace(hour=9, minute=30, second=0, microsecond=0)
            ctx = {
                "day": today,
                "session_open": session_open,
                "open_price": None,
                "minute_volume": {},
            }
            self.opening_context_by_ticker[ticker] = ctx

        session_open = ctx["session_open"]
        step = getattr(self, "_bar_step_minutes", 1)
        if now_est == session_open + timedelta(minutes=step) and ctx.get("open_price") is None:
            ctx["open_price"] = float(getattr(bar, "Open", getattr(bar, "open", 0.0)) or 0.0)

        minute_index = int((now_est - session_open).total_seconds() // 60) - step
        if 0 <= minute_index < 390:
            minute_volume = ctx.setdefault("minute_volume", {})
            if minute_index not in minute_volume:
                minute_volume[minute_index] = float(getattr(bar, "Volume", getattr(bar, "volume", 0.0)) or 0.0)
        return ctx

    @staticmethod
    def _opening_volume_first_n(ctx: dict[str, Any], minutes: int) -> float:
        minute_volume = ctx.get("minute_volume", {})
        total = 0.0
        for idx in range(max(0, int(minutes))):
            total += float(minute_volume.get(idx, 0.0))
        return total

    def _evaluate_ep_activation_proxy(
        self,
        *,
        ticker: str,
        intent: SetupIntent,
        now_est: datetime,
        bar: Any,
    ) -> dict[str, Any]:
        prev = self._get_previous_day_row(ticker, now_est.date())
        if prev is None:
            return {"status": "fail", "code": "EP_PREV_DAY_MISSING", "message": "Missing D-1 bar"}

        prev_close = _safe_float(prev.get("close"), 0.0) if hasattr(prev, "get") else _safe_float(prev["close"], 0.0)
        if prev_close <= 0:
            return {"status": "fail", "code": "EP_PREV_CLOSE_INVALID", "message": "Invalid D-1 close"}

        ctx = self._update_opening_context(ticker, bar, now_est)
        open_price = _safe_float(ctx.get("open_price"), 0.0)
        if open_price <= 0:
            return {"status": "pending"}

        min_gap_pct = _safe_float(intent.metadata.get("min_gap_pct", 0.0), 0.0)
        gap_pct = opening_gap_pct(open_price, prev_close)
        if gap_pct < min_gap_pct:
            return {
                "status": "fail",
                "code": "EP_GAP_UNDER_MIN",
                "message": "Gap below min_gap_pct",
                "evidence": {"gap_pct": gap_pct, "min_gap_pct": min_gap_pct, "gate_source": "proxy_fallback"},
            }

        opening_minutes = max(1, int(intent.metadata.get("opening_volume_window_minutes", 20) or 20))
        session_open = ctx["session_open"]
        deadline_mode = intent.metadata.get("opening_volume_mode") == "by_deadline"
        elapsed = int((now_est - session_open).total_seconds() // 60)
        if elapsed < opening_minutes and not deadline_mode:
            return {"status": "pending"}

        step = getattr(self, "_bar_step_minutes", 1)
        observed = min(opening_minutes, elapsed // step * step)
        if observed <= 0:
            return {"status": "pending"}
        if any(i not in ctx["minute_volume"] for i in range(0, observed, step)):
            return {"status": "fail", "code": "EP_OPENING_GAP", "message": "Missing opening volume bars"}
        basis = intent.metadata.get("opening_volume_basis", "daily")
        if basis == "same_window":
            prior = self._daily_history_before(ticker, now_est.date()).tail(20)
            expected = history_dates(now_est.date(), 20)
            observed_days = tuple(pd.to_datetime(prior.trading_day).dt.date)
            volumes = pd.to_numeric(prior.reindex(columns=["opening_volume"]).opening_volume, errors="coerce")
            valid = set(pd.to_datetime(prior.loc[volumes.ge(0) & volumes.lt(float("inf")), "trading_day"]).dt.date)
            if len(expected) != 20 or observed_days != expected or valid != set(expected):
                return {
                    "status": "fail",
                    "code": "EP_WINDOW_HISTORY_MISSING",
                    "message": "Incomplete opening history",
                    "evidence": {"missing_sessions": [str(d) for d in expected if d not in valid]},
                }
            adv20 = float(volumes.mean())
        else:
            adv20 = self._adv20_volume(ticker, now_est.date())
        if adv20 is None or adv20 <= 0:
            return {"status": "fail", "code": "EP_ADV20_MISSING", "message": "ADV20 missing/invalid"}
        opening_volume = self._opening_volume_first_n(ctx, observed)
        ratio = opening_volume / adv20 if adv20 > 0 else 0.0
        min_ratio = _safe_float(intent.metadata.get("min_opening_volume_ratio", 0.0), 0.0)
        if ratio < min_ratio:
            if observed < opening_minutes:
                return {"status": "pending"}
            return {
                "status": "fail",
                "code": "EP_OPENING_VOLUME_RATIO_UNDER_MIN",
                "message": "Opening volume ratio below min threshold",
                "evidence": {
                    "opening_volume_ratio": ratio,
                    "opening_volume_basis": basis,
                    "min_opening_volume_ratio": min_ratio,
                    "opening_volume_window_minutes": opening_minutes,
                    "observed_minutes": observed,
                    "gate_source": "proxy_fallback",
                },
            }
        return {
            "status": "pass",
            "evidence": {
                "gap_pct": gap_pct,
                "min_gap_pct": min_gap_pct,
                "opening_volume_ratio": ratio,
                "opening_volume_basis": basis,
                "min_opening_volume_ratio": min_ratio,
                "opening_volume_window_minutes": opening_minutes,
                "observed_minutes": observed,
                "gate_source": "proxy_fallback",
            },
        }

    def _ep_gate_source_mode(self) -> str:
        default_mode = "precomputed_preferred"
        try:
            cfg = getattr(self.run_config.setups, "episodic_pivot", None)
            raw = getattr(cfg, "premarket_gate_source_mode", default_mode)
        except builtins.Exception:
            raw = default_mode
        mode = str(raw or default_mode).strip().lower()
        if mode in {"precomputed_preferred", "require_precomputed", "proxy_only"}:
            return mode
        return default_mode

    def _evaluate_ep_activation(
        self,
        *,
        ticker: str,
        intent: SetupIntent,
        now_est: datetime,
        bar: Any,
    ) -> dict[str, Any]:
        if intent.setup_type != "episodic_pivot":
            return {"status": "pass"}

        mode = self._ep_gate_source_mode()
        if hasattr(self, "run_config") and self.run_config.setups.episodic_pivot.ah_pm_mode != "full":
            mode = "proxy_only"

        if mode == "proxy_only":
            proxy = self._evaluate_ep_activation_proxy(ticker=ticker, intent=intent, now_est=now_est, bar=bar)
            if proxy.get("status") == "pass":
                self.runtime_debug["ep_gate_proxy_fallback_pass"] = (
                    int(self.runtime_debug.get("ep_gate_proxy_fallback_pass", 0)) + 1
                )
            elif proxy.get("status") == "fail":
                self.runtime_debug["ep_gate_proxy_fallback_fail"] = (
                    int(self.runtime_debug.get("ep_gate_proxy_fallback_fail", 0)) + 1
                )
            return proxy

        day = now_est.date()
        pre = self._precomputed_premarket_row(ticker, day)
        min_gap_pct = _safe_float(intent.metadata.get("min_gap_pct", 0.0), 0.0)
        min_ratio = _safe_float(intent.metadata.get("min_opening_volume_ratio", 0.0), 0.0)

        if pre:
            gap_raw = pre.get("gap_vs_prev_close")
            rel_raw = pre.get("rel_premarket_volume_20d")
            gap_ratio = _safe_float(gap_raw, float("nan"))
            rel_ratio = _safe_float(rel_raw, float("nan"))
            has_gap = pd.notna(gap_ratio)
            has_rel = pd.notna(rel_ratio)

            if has_gap and has_rel:
                gap_pct = float(gap_ratio) * 100.0
                if gap_pct < min_gap_pct:
                    self.runtime_debug["ep_gate_precomputed_fail"] = (
                        int(self.runtime_debug.get("ep_gate_precomputed_fail", 0)) + 1
                    )
                    return {
                        "status": "fail",
                        "code": "EP_PRE_GAP_UNDER_MIN",
                        "message": "Premarket gap below min_gap_pct",
                        "evidence": {
                            "gate_source": "precomputed",
                            "gate_mode": mode,
                            "gap_pct": gap_pct,
                            "min_gap_pct": min_gap_pct,
                            "rel_premarket_volume_20d": float(rel_ratio),
                            "min_opening_volume_ratio": min_ratio,
                        },
                    }
                if float(rel_ratio) < min_ratio:
                    self.runtime_debug["ep_gate_precomputed_fail"] = (
                        int(self.runtime_debug.get("ep_gate_precomputed_fail", 0)) + 1
                    )
                    return {
                        "status": "fail",
                        "code": "EP_PRE_VOLUME_RATIO_UNDER_MIN",
                        "message": "Premarket relative volume below min threshold",
                        "evidence": {
                            "gate_source": "precomputed",
                            "gate_mode": mode,
                            "gap_pct": gap_pct,
                            "min_gap_pct": min_gap_pct,
                            "rel_premarket_volume_20d": float(rel_ratio),
                            "min_opening_volume_ratio": min_ratio,
                        },
                    }
                self.runtime_debug["ep_gate_precomputed_pass"] = (
                    int(self.runtime_debug.get("ep_gate_precomputed_pass", 0)) + 1
                )
                return {
                    "status": "pass",
                    "evidence": {
                        "gate_source": "precomputed",
                        "gate_mode": mode,
                        "gap_pct": gap_pct,
                        "min_gap_pct": min_gap_pct,
                        "opening_volume_ratio": float(rel_ratio),
                        "opening_volume_ratio_metric": "rel_premarket_volume_20d",
                        "min_opening_volume_ratio": min_ratio,
                    },
                }

            if mode == "require_precomputed":
                self.runtime_debug["ep_gate_precomputed_fail"] = (
                    int(self.runtime_debug.get("ep_gate_precomputed_fail", 0)) + 1
                )
                return {
                    "status": "fail",
                    "code": "EP_PRECOMPUTED_INCOMPLETE",
                    "message": "Premarket precomputed row missing required fields",
                    "evidence": {
                        "gate_source": "precomputed",
                        "gate_mode": mode,
                        "has_gap_vs_prev_close": bool(has_gap),
                        "has_rel_premarket_volume_20d": bool(has_rel),
                    },
                }

        elif mode == "require_precomputed":
            self.runtime_debug["ep_gate_precomputed_fail"] = (
                int(self.runtime_debug.get("ep_gate_precomputed_fail", 0)) + 1
            )
            return {
                "status": "fail",
                "code": "EP_PRECOMPUTED_MISSING",
                "message": "Premarket precomputed row missing for symbol/day",
                "evidence": {
                    "gate_source": "precomputed",
                    "gate_mode": mode,
                    "symbol": ticker,
                    "trade_day": str(day),
                },
            }

        fallback = self._evaluate_ep_activation_proxy(ticker=ticker, intent=intent, now_est=now_est, bar=bar)
        if fallback.get("status") == "pass":
            self.runtime_debug["ep_gate_proxy_fallback_pass"] = (
                int(self.runtime_debug.get("ep_gate_proxy_fallback_pass", 0)) + 1
            )
        elif fallback.get("status") == "fail":
            self.runtime_debug["ep_gate_proxy_fallback_fail"] = (
                int(self.runtime_debug.get("ep_gate_proxy_fallback_fail", 0)) + 1
            )
        return fallback

    def _resolve_stop_price_strict(
        self,
        *,
        ticker: str,
        today: date,
        bar: Any,
        intraday_state: IntradayState,
        stop_mode: str,
    ) -> tuple[float | None, str]:
        if stop_mode == "running_lod_at_entry":
            low = intraday_state.running_day_low
            if low is None:
                low = float(getattr(bar, "Low", getattr(bar, "low", 0.0)) or 0.0)
            if low > 0:
                return float(low), "ok"
            return None, "STOP_RUNNING_LOD_MISSING"

        prev = self._get_previous_day_row(ticker, today)
        if prev is None:
            return None, "STOP_DMINUS1_BAR_MISSING"

        if stop_mode == "dminus1_open":
            value = _safe_float(prev.get("open"), 0.0) if hasattr(prev, "get") else _safe_float(prev["open"], 0.0)
            return (float(value), "ok") if value > 0 else (None, "STOP_DMINUS1_OPEN_INVALID")

        if stop_mode == "dminus1_low":
            value = _safe_float(prev.get("low"), 0.0) if hasattr(prev, "get") else _safe_float(prev["low"], 0.0)
            return (float(value), "ok") if value > 0 else (None, "STOP_DMINUS1_LOW_INVALID")

        return None, "STOP_MODE_UNSUPPORTED"

    def _evaluate_stop_cap(
        self,
        *,
        ticker: str,
        today: date,
        setup_type: str,
        stop_cap_mode: str,
        entry_price: float,
        stop_price: float,
    ) -> dict[str, Any]:
        if stop_cap_mode == "off":
            return {"decision": "pass"}

        atr_period, adr_period, max_stop_multiple = self._cap_params_for_setup(setup_type)
        atr_value = self._compute_atr_dollar(ticker, today, atr_period)
        adr_value = self._compute_adr_dollar(ticker, today, adr_period)
        ranges = {
            "atr": float(atr_value) if atr_value is not None else None,
            "adr": float(adr_value) if adr_value is not None else None,
        }
        if atr_value is None or adr_value is None:
            if stop_cap_mode == "hard":
                return {
                    "decision": "block",
                    "code": "STOP_CAP_REFERENCE_MISSING",
                    "evidence": ranges,
                }
            return {
                "decision": "warn",
                "code": "STOP_CAP_REFERENCE_MISSING_WARN",
                "evidence": ranges,
            }

        # Keep the cap inclusive even for fractional means and 1.5x multipliers.
        risk_per_share = Fraction(str(entry_price)) - Fraction(str(stop_price))
        if risk_per_share <= 0:
            return {
                "decision": "block",
                "code": "STOP_NON_POSITIVE_RISK",
                "evidence": {"entry_price": entry_price, "stop_price": stop_price},
            }
        cap_ref = min(atr_value, adr_value)
        cap_limit = cap_ref * Fraction(str(max_stop_multiple))
        if risk_per_share > cap_limit:
            evidence = {
                "risk_per_share": float(risk_per_share),
                "cap_ref": float(cap_ref),
                "cap_limit": float(cap_limit),
                **ranges,
                "max_stop_multiple": max_stop_multiple,
            }
            if stop_cap_mode == "hard":
                return {"decision": "block", "code": "STOP_CAP_BREACH", "evidence": evidence}
            return {"decision": "warn", "code": "STOP_CAP_BREACH_WARN", "evidence": evidence}
        return {"decision": "pass"}

    def _trailing_ma_days_for_setup(self, setup_type: str) -> int:
        if setup_type == "common_breakout":
            return int(self.run_config.setups.common_breakout.trailing_ma_days)
        return int(self.run_config.setups.episodic_pivot.trailing_ma_days)

    def _ma_exit_execution_for_setup(self, setup_type: str) -> str:
        if setup_type == "common_breakout":
            return str(self.run_config.setups.common_breakout.ma_exit_execution)
        return str(self.run_config.setups.episodic_pivot.ma_exit_execution)

    def _trailing_switch_mode_for_setup(self, setup_type: str) -> str:
        if setup_type == "episodic_pivot":
            return str(self.run_config.setups.episodic_pivot.trailing_switch_mode)
        return "always"

    def _position_snapshot(self, position: PositionState) -> PositionSnapshot:
        return PositionSnapshot(
            experiment_id=self.runtime_experiment_id,
            symbol=position.symbol,
            qty_open=position.qty_open,
            entry_avg_price=position.entry_avg_price,
            entry_day=position.entry_day,
            setup_type=position.setup_type,
            initial_stop=position.initial_stop,
            dynamic_stop=position.dynamic_stop,
            partial_done=position.partial_done,
            scan_day=position.scan_day,
            trade_day=position.trade_day,
            trailing_ma_days=position.trailing_ma_days,
        )

    def _queue_exit_intent(self, intent: OrderIntent) -> bool:
        lot_id = str(intent.metadata.get("setup_lot_id", ""))
        if not lot_id:
            return False
        position = self.positions_by_lot.get(lot_id)
        if not position or position.qty_open <= 0:
            return False
        reserved = self.pending_exit_qty_by_lot.get(lot_id, 0)
        if str(intent.metadata.get("exit_reason", "")).startswith("partial_exit_day") and (
            position.partial_done or reserved
        ):
            return False
        available = max(0, position.qty_open - reserved)
        if available <= 0:
            return False
        qty = min(int(intent.qty), available)
        if qty <= 0:
            return False
        adjusted = OrderIntent(
            experiment_id=intent.experiment_id,
            symbol=intent.symbol,
            side=intent.side,
            order_type=intent.order_type,
            signal_ts_utc=intent.signal_ts_utc,
            created_ts_utc=intent.created_ts_utc,
            earliest_exec_ts_utc=intent.earliest_exec_ts_utc,
            qty=qty,
            trigger_price=intent.trigger_price,
            limit_price=intent.limit_price,
            stop_price=intent.stop_price,
            metadata={"rule_version": position.rule_version, **intent.metadata},
        )
        self.order_queue.enqueue(adjusted)
        self.pending_exit_qty_by_lot[lot_id] = reserved + qty
        self.runtime_debug["order_intents_enqueued"] += 1
        self.runtime_debug["exit_orders_enqueued"] += 1
        return True

    def _on_daily_bar(self, ticker: str, bar: Any) -> None:
        self.runtime_debug["daily_bars"] += 1
        if getattr(bar, "IsFillForward", False):
            return
        day = getattr(bar, "Time", bar.EndTime).date()
        row = {
            "ticker": ticker,
            "trading_day": day,
            "open": float(bar.Open),
            "high": float(bar.High),
            "low": float(bar.Low),
            "close": float(bar.Close),
            "volume": float(bar.Volume),
        }
        if hasattr(self, "nominal_closes"):
            # Only consume the value corresponding to the just completed LEAN session.
            row["nominal_close"] = self.nominal_closes[ticker].get(str(day))
        opening = getattr(self, "opening_context_by_ticker", {}).get(ticker, {})
        if opening.get("day") == day:
            minutes = self.run_config.setups.episodic_pivot.opening_volume_window_minutes
            if all(i in opening["minute_volume"] for i in range(0, minutes, self._bar_step_minutes)):
                row["opening_volume"] = self._opening_volume_first_n(opening, minutes)
        hist = self.daily_history[ticker]
        hist.loc[len(hist)] = row
        self.daily_history[ticker] = hist

        self._evaluate_position_close(ticker, day, hist)
        self._scan_daily_history(ticker, day, hist, self._scan_time(day))

    def _reentry_signals(self, ticker: str, day: date, hist: pd.DataFrame, ctx: DailyScanContext) -> list[SetupSignal]:
        """A separate one-session opportunity after a completed same-day stop."""
        signals = []
        for kind in ("common_breakout", "episodic_pivot"):
            stopped = getattr(self, "stopped_entries", {}).get((ticker, kind))
            if not stopped or stopped[0] != day:
                continue
            if hist.iloc[-1]["trading_day"] != day or day >= ctx.signal_day:
                raise ValueError("Re-entry requires a completed previous session")
            _, parent, version = stopped
            signals.append(
                SetupSignal(
                    symbol=ticker,
                    setup_type=kind,
                    signal_ts_utc=ctx.generated_at_utc,
                    trading_day=ctx.signal_day,
                    breakout_level=float(hist.iloc[-1]["high"]),
                    metadata={
                        "rule_version": version + "_retry5",
                        "reentry_of": parent,
                        "breakout_level_mode": "prior_high",
                        "confirm_close": True,
                    },
                )
            )
        return signals

    def _scan_daily_history(self, ticker: str, day: date, hist: pd.DataFrame, available: datetime) -> None:
        signal_day = self._next_trading_day(day)
        if signal_day > self.run_config.period.end_date:
            return
        # The prepared daily features include after-hours data through 20:00 ET.
        # The exchange consolidator delivers its bar at the regular close.
        ctx = DailyScanContext(signal_day=signal_day, generated_at_utc=available)

        close_value = float(hist.iloc[-1]["close"])
        universe_eval = self._evaluate_universe_filters(
            ticker=ticker,
            day=day,
            signal_day=signal_day,
            hist=hist,
            close_value=close_value,
        )
        passed_universe = True
        rejection_code: str | None = None
        rejection_evidence: dict[str, Any] = {}
        if isinstance(universe_eval, tuple) and len(universe_eval) == 3:
            passed_universe = bool(universe_eval[0])
            rejection_code = str(universe_eval[1]) if universe_eval[1] else None
            rejection_evidence = universe_eval[2] if isinstance(universe_eval[2], dict) else {}
        elif isinstance(universe_eval, bool):
            passed_universe = universe_eval
        if not passed_universe:
            self._trace_setup_event(
                "scanner_rejected",
                scan_available_utc=available.isoformat(),
                symbol=ticker,
                setup_type="scanner_global",
                scan_day=str(day),
                trade_day=str(signal_day),
                reason_code=str(rejection_code or "UNIVERSE_FILTER_REJECTED"),
                evidence=rejection_evidence,
            )
            return

        setups = []
        if self.run_config.setups.common_breakout.enabled:
            profile = self.run_config.setups.common_breakout.formation_profile
            if profile == "legacy":
                setups.extend(self.common_adapter.compute_setups(hist, ctx))
            else:
                details = {}
                setups.extend(self.common_adapter.compute_setups(
                    hist, ctx, evidence=details, incomplete=self.incomplete_sessions[ticker]
                ))
                self._trace_setup_event(
                    "formation_evaluated", symbol=ticker, setup_type="common_breakout", profile=profile,
                    scan_day=str(day), trade_day=str(signal_day), scan_available_utc=available.isoformat(),
                    evidence=details,
                )
        if self.run_config.setups.episodic_pivot.enabled:
            setups.extend(self.ep_adapter.compute_setups(hist, ctx))
        setups.extend(self._reentry_signals(ticker, day, hist, ctx))
        self.runtime_debug["setups_generated"] += len(setups)

        intents = self.pending_intents_by_day.setdefault(signal_day, [])
        created_intents = 0
        for setup in setups:
            parent = setup.metadata.get("reentry_of")
            ladder = [5] if parent else self._entry_ladder_for_setup(setup.setup_type)
            stop_mode = "running_lod_at_entry" if parent else self._stop_mode_for_setup(setup.setup_type)
            stop_cap_mode = self._stop_cap_mode_for_setup(setup.setup_type)
            for stage_idx, stage_min in enumerate(ladder, start=1):
                setup_lot_id = f"{setup.symbol}|{signal_day}|{setup.setup_type}|s{stage_min}"
                if parent:
                    setup_lot_id += "|retry"
                stage_metadata = {
                    **setup.metadata,
                    "scan_day": str(day),
                    "trade_day": str(signal_day),
                    "entry_stage": int(stage_min),
                    "entry_stage_index": int(stage_idx),
                    "setup_lot_id": setup_lot_id,
                    "entry_ladder_minutes": ladder,
                    "stop_mode": stop_mode,
                    "stop_cap_mode": stop_cap_mode,
                }
                intents.append(
                    SetupIntent(
                        experiment_id=self.runtime_experiment_id,
                        symbol=setup.symbol,
                        setup_type=setup.setup_type,
                        source_signal_ts_utc=setup.signal_ts_utc,
                        trade_day=setup.trading_day,
                        breakout_level=setup.breakout_level,
                        stop_level=setup.stop_level,
                        metadata=stage_metadata,
                    )
                )
                created_intents += 1
                self._trace_setup_event(
                    "candidate_created",
                    scan_available_utc=available.isoformat(),
                    symbol=setup.symbol,
                    setup_type=setup.setup_type,
                    setup_lot_id=setup_lot_id,
                    trade_day=str(signal_day),
                    entry_stage=int(stage_min),
                    scan_day=str(day),
                    rule_version=setup.metadata.get("rule_version"),
                    breakout_level=setup.breakout_level,
                    universe=rejection_evidence,
                    **({"reentry_of": parent} if parent else {}),
                    **({"ma_contact": setup.metadata["ma_contact"]} if "ma_contact" in setup.metadata else {}),
                )
        self.runtime_debug["intents_created"] += created_intents
        self._sorted_intents_by_day[signal_day] = sorted(intents, key=self._intent_sort_key)

    def _scan_time(self, day: date) -> datetime:
        now = getattr(self, "UtcTime", None)
        if now is None:
            return regular_close_utc(day)
        return now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC)

    def _evaluate_position_close(self, ticker: str, day: date, hist: pd.DataFrame) -> None:
        # Universe eligibility only applies to new positions.
        symbol_lots = self._lots_for_symbol(ticker)
        if not symbol_lots:
            return
        max_holding_days = self.run_config.execution.max_holding_days
        for lot_id, position in symbol_lots:
            if position.last_exit_signal_day == day:
                continue

            snapshot = self._position_snapshot(position)
            ma_plan = evaluate_daily_ma_exit(
                snapshot,
                hist,
                scan_day=day,
                available_at=self._scan_time(day),
                ma_exit_execution=self._ma_exit_execution_for_setup(position.setup_type),
                trailing_switch_mode=self._trailing_switch_mode_for_setup(position.setup_type),
            )
            if ma_plan:
                intent = OrderIntent(
                    experiment_id=self.runtime_experiment_id,
                    symbol=ticker,
                    side="SELL",
                    order_type="MARKET",
                    signal_ts_utc=ma_plan.signal_ts_utc,
                    created_ts_utc=ma_plan.signal_ts_utc,
                    earliest_exec_ts_utc=ma_plan.signal_ts_utc + self._intent_delay(),
                    qty=ma_plan.qty,
                    metadata={
                        "role": "exit",
                        "setup_type": position.setup_type,
                        "scan_day": position.scan_day,
                        "trade_day": position.trade_day,
                        "exit_reason": ma_plan.reason,
                        "leakage_guard": "strict_t_plus_1",
                        "setup_lot_id": lot_id,
                        "entry_stage": position.entry_stage,
                        "stop_mode": position.stop_mode,
                    },
                )
                if self._queue_exit_intent(intent):
                    self.runtime_debug["ma_exit_signals"] += 1
                    position.last_exit_signal_day = day

            if max_holding_days is not None and len(
                us_equity_sessions(position.entry_day + timedelta(days=1), day)
            ) >= int(max_holding_days):
                signal_ts = self._scan_time(day)
                intent = OrderIntent(
                    experiment_id=self.runtime_experiment_id,
                    symbol=ticker,
                    side="SELL",
                    order_type="MARKET",
                    signal_ts_utc=signal_ts,
                    created_ts_utc=signal_ts,
                    earliest_exec_ts_utc=signal_ts + self._intent_delay(),
                    qty=position.qty_open,
                    metadata={
                        "role": "exit",
                        "setup_type": position.setup_type,
                        "scan_day": position.scan_day,
                        "trade_day": position.trade_day,
                        "exit_reason": "max_holding_days",
                        "leakage_guard": "strict_t_plus_1",
                        "setup_lot_id": lot_id,
                        "entry_stage": position.entry_stage,
                        "stop_mode": position.stop_mode,
                    },
                )
                if self._queue_exit_intent(intent):
                    position.last_exit_signal_day = day

            settings = getattr(self.run_config.setups, position.setup_type)
            if (
                getattr(settings, "breakeven_after_2r", False)
                and position.last_exit_signal_day != day
                and position.breakeven_armed_on is None
                and position.dynamic_stop < position.entry_avg_price
                and reached_two_r(position.entry_avg_price, position.initial_stop, hist.iloc[-1]["close"])
            ):
                # The daily consolidator can fire before OnData for the final minute.
                # Never apply the newly observed close to that minute's low.
                position.breakeven_armed_on = day

    def _last_session(self) -> date:
        end = self.run_config.period.end_date
        return us_equity_sessions(end - timedelta(days=14), end)[-1]

    def _is_close_window(self, now_est: datetime) -> bool:
        remaining = self._session_end(now_est) - now_est.hour * 60 - now_est.minute
        # Keep a complete bar before the close for execution. A 60m feed
        # aligned to 09:30 has its last regular bar end at 15:30 (12:30 on half days).
        return self._bar_step_minutes < remaining <= 2 * self._bar_step_minutes

    def _submit_order_intent(self, intent: OrderIntent, now_utc: datetime) -> None:
        symbol = self.symbol_map[intent.symbol]
        signed_qty = -abs(intent.qty) if intent.side.upper() == "SELL" else abs(intent.qty)
        if not signed_qty:
            return

        # Persist the intent (including all risk fields) before handing control to
        # LEAN. It can call OnOrderEvent before returning the order ID. Journal
        # such callbacks immediately and book them in order once the ID is known.
        intent_id = self.runtime_debug["orders_submitted"] + 1
        tag = self._build_order_tag(intent, intent_id, now_utc)
        meta = {
            **intent.metadata,
            "intent_id": intent_id,
            "symbol": intent.symbol,
            "role": str(intent.metadata.get("role", "entry")),
            "side": intent.side.upper(),
            "order_type": intent.order_type,
            "signal_ts_utc": intent.signal_ts_utc,
            "created_ts_utc": intent.created_ts_utc,
            "earliest_exec_ts_utc": intent.earliest_exec_ts_utc,
            "submit_ts_utc": now_utc,
            "trigger_price": intent.trigger_price,
            "stop_price": intent.stop_price,
            "qty": abs(signed_qty),
            "remaining_qty": abs(signed_qty),
            "order_tag": tag,
        }
        if not hasattr(self, "order_intents"):
            self.order_intents = {}
        self.order_intents[intent_id] = meta
        self._early_callbacks = []
        try:
            ticket = self.MarketOrder(symbol, signed_qty, True, tag)
            meta["order_id"] = int(ticket.OrderId)
            self.order_meta[int(ticket.OrderId)] = meta
            self.runtime_debug["orders_submitted"] = intent_id
        except builtins.Exception:
            self._finish_order(meta, "invalid")
            raise
        finally:
            early = self._early_callbacks
            self._early_callbacks = None
            for raw in early:
                self._book_order_event(raw)

        # Some immediate brokerage rejections only return an invalid ticket.
        status = order_status(getattr(ticket, "Status", ""))
        if status in {"invalid", "canceled", "rejected"}:
            self._finish_order(meta, status)

    def _release_exit_qty(self, lot_id: str, qty: int) -> None:
        remaining = self.pending_exit_qty_by_lot.get(lot_id, 0) - qty
        if remaining > 0:
            self.pending_exit_qty_by_lot[lot_id] = remaining
        else:
            self.pending_exit_qty_by_lot.pop(lot_id, None)

    def _finish_order(self, meta: dict[str, Any], status: str) -> None:
        if meta.get("terminal_status"):
            return
        meta["terminal_status"] = status
        lot_id = str(meta.get("setup_lot_id", ""))
        if meta.get("role") == "entry":
            getattr(self, "reserved_entry_lots", set()).discard(lot_id)
        unfilled = int(meta.get("remaining_qty", 0))
        if unfilled and meta.get("role") == "exit":
            self._release_exit_qty(lot_id, unfilled)
        elif unfilled and lot_id not in self.positions_by_lot:
            self.submitted_lot_ids.discard(lot_id)
        if status != "filled":
            if meta.get("role") == "entry" and hasattr(self, "setup_trace_events"):
                self._trace_setup_event(
                    "entry_rejected",
                    symbol=meta["symbol"],
                    setup_type=meta.get("setup_type"),
                    setup_lot_id=lot_id,
                    trade_day=meta.get("trade_day"),
                    entry_stage=meta.get("entry_stage"),
                    reason_code=f"ENTRY_ORDER_{status.upper()}",
                    evidence={"order_id": meta.get("order_id"), "order_status": status},
                )
            key = "orders_canceled" if status == "canceled" else "orders_rejected"
            self.runtime_debug[key] = self.runtime_debug.get(key, 0) + 1

    @staticmethod
    def _build_order_tag(intent: OrderIntent, intent_id: int | None = None, submit_ts: datetime | None = None) -> str:
        payload = {
            "intent_id": str(intent_id or ""),
            "role": str(intent.metadata.get("role", "entry")),
            "side": str(intent.side).upper(),
            "symbol": str(intent.symbol),
            "setup_type": str(intent.metadata.get("setup_type", "unknown")),
            "signal_ts_utc": utc_iso(intent.signal_ts_utc),
            "submit_ts_utc": utc_iso(submit_ts),
            "stop_price": str(intent.stop_price or ""),
            "trailing_ma_days": str(intent.metadata.get("trailing_ma_days", "")),
            "rule_version": str(intent.metadata.get("rule_version", "")),
            "trade_day": str(intent.metadata.get("trade_day", "")),
            "scan_day": str(intent.metadata.get("scan_day", "")),
            "exit_reason": str(intent.metadata.get("exit_reason", "")),
            "leakage_guard": str(intent.metadata.get("leakage_guard", "strict_t_plus_1")),
            "setup_lot_id": str(intent.metadata.get("setup_lot_id", "")),
            "entry_stage": str(int(intent.metadata.get("entry_stage", 0) or 0)),
            "stop_mode": str(intent.metadata.get("stop_mode", "")),
        }
        encoded = "|".join(f"{key}={quote(value, safe='')}" for key, value in payload.items())
        return f"{ORDER_TAG_PREFIX}{encoded}"

    @staticmethod
    def _parse_order_tag(tag: str) -> dict[str, str]:
        payload = tag[len(ORDER_TAG_PREFIX) :] if tag.startswith(ORDER_TAG_PREFIX) else tag
        parsed: dict[str, str] = {}
        for part in payload.split("|"):
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            try:
                parsed[key] = unquote(value)
            except builtins.Exception:
                parsed[key] = value
        return parsed

    def _untracked_order(self, order_id: int) -> dict[str, Any]:
        try:
            order = self.Transactions.GetOrderById(order_id)
        except builtins.Exception:
            order = None
        tag = str(getattr(order, "Tag", "") or "")
        # A brokerage liquidation has no strategy lot. Keep the full event,
        # account for it FIFO and flag the missing intent for review.
        return {
            "order_tag": tag,
            "exit_reason": tag or "untracked_order",
            "submit_ts_utc": getattr(order, "Time", None),
            "order_type": str(getattr(order, "Type", "unknown")),
        }

    def _apply_entry_fill(self, ticker: str, qty: int, price: float, meta: dict[str, Any]) -> None:
        if qty <= 0:
            return

        lot_id = str(meta.get("setup_lot_id", ""))
        if not lot_id:
            lot_id = (
                f"{ticker}|{meta.get('trade_day', '')}|{meta.get('setup_type', 'unknown')}"
                f"|s{int(meta.get('entry_stage', 0) or 0)}"
            )
        position = self.positions_by_lot.get(lot_id)
        if position and position.qty_open > 0:
            total_cost = position.entry_avg_price * position.qty_open + price * qty
            new_qty = position.qty_open + qty
            position.entry_avg_price = total_cost / max(1, new_qty)
            position.qty_open = new_qty
            position.dynamic_stop = max(0.0, position.dynamic_stop)
            position.last_entry_signal_ts_utc = str(meta.get("signal_ts_utc", ""))
            return

        trade_day = meta.get("fill_day") or _parse_date(meta.get("trade_day")) or self.Time.date()
        stop_price = _safe_float(meta.get("stop_price", 0.0), 0.0)
        entry_stage = int(meta.get("entry_stage", 0) or 0)
        stop_mode = str(meta.get("stop_mode", "running_lod_at_entry") or "running_lod_at_entry")
        self.positions_by_lot[lot_id] = PositionState(
            setup_lot_id=lot_id,
            symbol=ticker,
            qty_open=qty,
            entry_avg_price=price,
            entry_day=trade_day,
            setup_type=str(meta.get("setup_type", "unknown")),
            entry_stage=entry_stage,
            stop_mode=stop_mode,
            initial_stop=stop_price,
            dynamic_stop=stop_price,
            partial_done=False,
            scan_day=str(meta.get("scan_day", "")),
            trade_day=str(meta.get("trade_day", "")),
            trailing_ma_days=int(meta.get("trailing_ma_days", 10) or 10),
            last_entry_signal_ts_utc=str(meta.get("signal_ts_utc", "")),
            last_exit_signal_day=None,
            rule_version=str(meta.get("rule_version", "")),
        )

    def _apply_exit_fill(
        self, ticker: str, qty: int, meta: dict[str, Any], *, fill_day: date | None = None
    ) -> int:
        target = str(meta.get("setup_lot_id", ""))
        remaining = qty
        for lot_id, position in self._lots_for_symbol(ticker):
            if target and target != lot_id:
                continue
            consumed = min(remaining, position.qty_open)
            remaining -= consumed
            position.qty_open -= consumed
            if str(meta.get("exit_reason", "")).startswith("partial_exit_day"):
                position.partial_done = True
                cb_cfg = self.run_config.setups.common_breakout
                if getattr(cb_cfg, "move_stop_to_be_after_partial", True):
                    position.dynamic_stop = max(position.dynamic_stop, position.entry_avg_price)

            if position.qty_open == 0:
                self.positions_by_lot.pop(lot_id)
                if not self._lots_for_symbol(ticker):
                    self.pending_symbols.discard(ticker)
                    if (
                        fill_day is not None
                        and meta.get("exit_reason") == "intraday_stop"
                        and position.entry_day == fill_day
                        and not lot_id.endswith("|retry")
                        and getattr(getattr(self.run_config.setups, position.setup_type), "reentry_after_stop", False)
                    ):
                        self.stopped_entries[ticker, position.setup_type] = (fill_day, lot_id, position.rule_version)
            if not remaining:
                break

        if remaining:
            self.runtime_debug["position_underflow_blocked"] += 1
        return qty - remaining

    def _queue_breached_stop(self, meta: dict[str, Any], qty: int, when: datetime) -> None:
        # An entry that gaps through its planned stop cannot be undone. Keep
        # the actual fill and sell the exposed shares at the next allowed bar.
        reason = "entry_at_or_below_stop"
        self.runtime_debug[reason] = self.runtime_debug.get(reason, 0) + 1
        self._queue_exit_intent(
            OrderIntent(
                experiment_id=self.runtime_experiment_id,
                symbol=meta["symbol"],
                side="SELL",
                order_type="MARKET",
                signal_ts_utc=when,
                created_ts_utc=when,
                earliest_exec_ts_utc=when + self._intent_delay(),
                qty=qty,
                metadata={
                    "role": "exit",
                    "exit_reason": reason,
                    "setup_lot_id": meta["setup_lot_id"],
                    "setup_type": meta.get("setup_type", "unknown"),
                    "entry_stage": meta.get("entry_stage", 0),
                    "stop_mode": meta.get("stop_mode", ""),
                    "scan_day": meta.get("scan_day", ""),
                    "trade_day": meta.get("trade_day", ""),
                },
            )
        )

    def _queue_forced_flatten(self, ticker: str, now_utc: datetime, reason: str, keep: int = 0) -> None:
        symbol_lots = self._lots_for_symbol(ticker)
        remaining = sum(pos.qty_open - self.pending_exit_qty_by_lot.get(key, 0) for key, pos in symbol_lots) - keep
        for lot_id, position in symbol_lots:
            sell = min(remaining, position.qty_open - self.pending_exit_qty_by_lot.get(lot_id, 0))
            if sell <= 0:
                continue
            intent = OrderIntent(
                experiment_id=self.runtime_experiment_id,
                symbol=ticker,
                side="SELL",
                order_type="MARKET",
                signal_ts_utc=now_utc,
                created_ts_utc=now_utc,
                earliest_exec_ts_utc=now_utc + self._intent_delay(),
                qty=sell,
                metadata={
                    "role": "exit",
                    "setup_type": position.setup_type,
                    "scan_day": position.scan_day,
                    "trade_day": position.trade_day,
                    "exit_reason": reason,
                    "leakage_guard": "strict_t_plus_1",
                    "setup_lot_id": lot_id,
                    "entry_stage": position.entry_stage,
                    "stop_mode": position.stop_mode,
                },
            )
            if self._queue_exit_intent(intent):
                remaining -= sell
                self.runtime_debug["forced_flatten_signals"] += 1

    def _process_exit_rules(self, data: Any, now_est: datetime, now_utc: datetime) -> None:
        if self._exit_session_scope == "rth_only" and not self._is_regular_bar(now_est):
            return

        close_window = self._is_close_window(now_est)
        end_flatten = (
            self.run_config.execution.force_flatten_on_end and now_est.date() == self._last_session() and close_window
        )
        flatten_reason = "force_flatten_end" if end_flatten else "no_overnight"
        flattened_symbols: set[str] = set()

        for lot_id, position in list(self.positions_by_lot.items()):
            ticker = position.symbol
            symbol = self.symbol_map.get(ticker)
            if symbol is None or symbol not in data.Bars:
                continue
            bar = data.Bars[symbol]
            if getattr(bar, "IsFillForward", False):
                continue
            armed = getattr(position, "breakeven_armed_on", None)
            if armed is not None and now_est.date() > armed and position.dynamic_stop < position.entry_avg_price:
                position.dynamic_stop = position.entry_avg_price
                self._trace_setup_event(
                    "stop_raised",
                    symbol=ticker,
                    setup_type=position.setup_type,
                    setup_lot_id=lot_id,
                    armed_on=str(armed),
                    stop_price=position.dynamic_stop,
                )
            snapshot = self._position_snapshot(position)

            stop_intent = evaluate_intraday_stop(snapshot, bar, now_utc, bar_step_minutes=self._bar_step_minutes)
            if stop_intent:
                stop_intent = OrderIntent(
                    experiment_id=stop_intent.experiment_id,
                    symbol=stop_intent.symbol,
                    side=stop_intent.side,
                    order_type=stop_intent.order_type,
                    signal_ts_utc=stop_intent.signal_ts_utc,
                    created_ts_utc=stop_intent.created_ts_utc,
                    earliest_exec_ts_utc=stop_intent.earliest_exec_ts_utc,
                    qty=stop_intent.qty,
                    trigger_price=stop_intent.trigger_price,
                    limit_price=stop_intent.limit_price,
                    stop_price=stop_intent.stop_price,
                    metadata={
                        **stop_intent.metadata,
                        "setup_lot_id": lot_id,
                        "entry_stage": position.entry_stage,
                        "stop_mode": position.stop_mode,
                    },
                )
            if stop_intent and self._queue_exit_intent(stop_intent):
                self.runtime_debug["intraday_stop_signals"] += 1

            partial_intent = evaluate_partial_exit(
                snapshot,
                now_est,
                self.run_config.setups.common_breakout,
                now_utc=now_utc,
                close_window=close_window,
                bar_step_minutes=self._bar_step_minutes,
                share_units=self._share_units(ticker, now_est.date()),
            )
            if partial_intent:
                partial_intent = OrderIntent(
                    experiment_id=partial_intent.experiment_id,
                    symbol=partial_intent.symbol,
                    side=partial_intent.side,
                    order_type=partial_intent.order_type,
                    signal_ts_utc=partial_intent.signal_ts_utc,
                    created_ts_utc=partial_intent.created_ts_utc,
                    earliest_exec_ts_utc=partial_intent.earliest_exec_ts_utc,
                    qty=partial_intent.qty,
                    trigger_price=partial_intent.trigger_price,
                    limit_price=partial_intent.limit_price,
                    stop_price=partial_intent.stop_price,
                    metadata={
                        **partial_intent.metadata,
                        "setup_lot_id": lot_id,
                        "entry_stage": position.entry_stage,
                        "stop_mode": position.stop_mode,
                    },
                )
            if partial_intent and self._queue_exit_intent(partial_intent):
                self.runtime_debug["partial_exit_signals"] += 1

            if (
                (not self.run_config.execution.allow_overnight and close_window) or end_flatten
            ) and ticker not in flattened_symbols:
                self._queue_forced_flatten(ticker, now_utc, flatten_reason)
                flattened_symbols.add(ticker)

        overnight = getattr(self.run_config.execution, "max_overnight_fraction", None)
        if close_window and overnight and not end_flatten and self.run_config.execution.allow_overnight:
            for ticker in sorted({p.symbol for p in self.positions_by_lot.values()}):
                symbol = self.symbol_map[ticker]
                if symbol not in data.Bars or getattr(data.Bars[symbol], "IsFillForward", False):
                    continue
                price = float(data.Bars[symbol].Close)
                units = self._share_units(ticker, now_est.date())
                cap = float(self.Portfolio.TotalPortfolioValue) * overnight
                keep = max(0, int(cap / (price * units))) * units
                self._queue_forced_flatten(ticker, now_utc, "overnight_cap", keep)

    def _orh_window_for_setup(self, setup_type: str) -> int:
        if setup_type == "common_breakout":
            return int(self.run_config.setups.common_breakout.orh_window_minutes)
        if setup_type == "episodic_pivot":
            return int(self.run_config.setups.episodic_pivot.orh_window_minutes)
        return 5

    def _get_intraday_state(
        self,
        ticker: str,
        day: date,
        now_est: datetime,
        setup_type: str = "",
        *,
        orh_window_override: int | None = None,
        state_suffix: str = "",
    ) -> IntradayState:
        orh_window = (
            int(orh_window_override)
            if orh_window_override is not None
            else (self._orh_window_for_setup(setup_type) if setup_type else 5)
        )
        suffix = f"|{state_suffix}" if state_suffix else ""
        cache_key = f"{ticker}|{setup_type}|w{orh_window}{suffix}" if setup_type else f"{ticker}|w{orh_window}{suffix}"
        state = self.intraday_state.get(cache_key)
        if state and state.day == day:
            return state

        session_open = now_est.replace(hour=9, minute=30, second=0, microsecond=0)
        state = IntradayState(
            day=day,
            orh_window_minutes=orh_window,
            open_range_end_est=session_open + timedelta(minutes=orh_window),
        )
        self.intraday_state[cache_key] = state
        return state

    def _entry_allowed(self, ticker: str, setup_type: str, *, reentry: bool = False) -> bool:
        # A held lot survives midnight. An unfilled order already reserves a slot.
        if len(self.positions_by_lot.keys() | self.reserved_entry_lots) >= self.run_config.execution.max_positions:
            return False
        occupied = [
            key
            for key in self.submitted_lot_ids | self.reserved_entry_lots | self.positions_by_lot.keys()
            if key.startswith(f"{ticker}|")
        ]
        if not occupied:
            return True
        if reentry or any(key.endswith("|retry") for key in occupied):
            return False
        return getattr(self.run_config.setups, setup_type).allow_scale_in

    def _process_entry_rules(self, data: Any, now_est: datetime, now_utc: datetime) -> None:
        if self._order_session_scope == "rth_only" and not self._is_regular_bar(now_est, include_end=False):
            return
        if (
            not self.run_config.execution.allow_overnight
            or getattr(self.run_config.execution, "max_overnight_fraction", None) is not None
            or (self.run_config.execution.force_flatten_on_end and now_est.date() == self._last_session())
        ) and now_est.hour * 60 + now_est.minute >= self._session_end(now_est) - 3 * self._bar_step_minutes:
            return

        today = now_est.date()
        day_intents = self.pending_intents_by_day.get(today, [])
        if not day_intents:
            return

        sorted_day_intents = self._sorted_intents_by_day.get(today)
        if sorted_day_intents is None:
            sorted_day_intents = sorted(day_intents, key=self._intent_sort_key)
            self._sorted_intents_by_day[today] = sorted_day_intents

        reserved_margin = 0.0
        opening_context_updated: set[str] = set()
        for intent in sorted_day_intents:
            ticker = intent.symbol
            lot_id = str(intent.metadata.get("setup_lot_id", ""))
            if not lot_id:
                continue
            if (
                lot_id in self.submitted_lot_ids
                or lot_id in self.blocked_lot_ids_today
                or lot_id in self.positions_by_lot
            ):
                continue

            symbol = self.symbol_map.get(ticker)
            if symbol is None or symbol not in data.Bars:
                continue
            bar = data.Bars[symbol]
            if getattr(bar, "IsFillForward", False):
                continue
            if intent.setup_type == "episodic_pivot" and ticker not in opening_context_updated:
                self._update_opening_context(ticker, bar, now_est)
                opening_context_updated.add(ticker)
            bar_high = float(getattr(bar, "High", getattr(bar, "high", 0.0)) or 0.0)
            bar_low = float(getattr(bar, "Low", getattr(bar, "low", 0.0)) or 0.0)
            if bar_high <= 0:
                continue

            stage_min = int(intent.metadata.get("entry_stage", 1) or 1)
            state = self._get_intraday_state(
                ticker,
                today,
                now_est,
                setup_type=intent.setup_type,
                orh_window_override=stage_min,
                state_suffix=lot_id if intent.metadata.get("reentry_of") else f"{intent.setup_type}|s{stage_min}",
            )
            trigger = state.confirmed_trigger(
                now_est, self._bar_step_minutes, bar_high, bar_low, float(bar.Close), intent
            )
            if trigger is None:
                continue
            parent = intent.metadata.get("reentry_of")
            if not self._entry_allowed(ticker, intent.setup_type, reentry=bool(parent)):
                reason = (
                    "ENTRY_POSITION_LIMIT"
                    if (
                        len(self.positions_by_lot.keys() | self.reserved_entry_lots)
                        >= self.run_config.execution.max_positions
                    )
                    else "ENTRY_ALREADY_USED"
                )
                if state.blocked_reason != reason:
                    state.blocked_reason = reason
                    self._trace_setup_event(
                        "entry_rejected",
                        symbol=ticker,
                        setup_type=intent.setup_type,
                        setup_lot_id=lot_id,
                        trade_day=str(today),
                        entry_stage=stage_min,
                        reason_code=reason,
                        message="Trigger observed but entry is not allowed",
                        evidence={"trigger": trigger},
                    )
                continue

            if parent:
                # This is a new technical breakout, not evidence of another overnight event.
                ep_gate = {"status": "pass", "evidence": {"reentry_of": parent, "prior_high": intent.breakout_level}}
            else:
                ep_gate = self._evaluate_ep_activation(ticker=ticker, intent=intent, now_est=now_est, bar=bar)
            if ep_gate.get("status") == "pending":
                continue
            if ep_gate.get("status") == "fail":
                self.runtime_debug["entry_blocked_ep_gate"] += 1
                self.blocked_lot_ids_today.add(lot_id)
                self._trace_setup_event(
                    "entry_rejected",
                    symbol=ticker,
                    setup_type=intent.setup_type,
                    setup_lot_id=lot_id,
                    trade_day=str(today),
                    entry_stage=stage_min,
                    reason_code=str(ep_gate.get("code", "EP_GATE_FAILED")),
                    message=str(ep_gate.get("message", "EP activation failed")),
                    evidence=ep_gate.get("evidence", {}),
                )
                continue

            stop_mode = self._normalize_stop_mode(str(intent.metadata.get("stop_mode", "")))
            stop_price, stop_status = self._resolve_stop_price_strict(
                ticker=ticker,
                today=today,
                bar=bar,
                intraday_state=state,
                stop_mode=stop_mode,
            )
            if stop_price is None:
                self.runtime_debug["entry_blocked_stop_data_missing"] += 1
                self.blocked_lot_ids_today.add(lot_id)
                self._trace_setup_event(
                    "entry_rejected",
                    symbol=ticker,
                    setup_type=intent.setup_type,
                    setup_lot_id=lot_id,
                    trade_day=str(today),
                    entry_stage=stage_min,
                    reason_code=stop_status,
                    message="Stop reference missing/invalid",
                    evidence={"stop_mode": stop_mode},
                )
                continue

            # A breakout may be far above the ORH by the time the volume gate opens.
            sizing_price = max(trigger, float(bar.Close))
            stop_cap_mode = self._stop_cap_mode_for_setup(intent.setup_type)
            cap_decision = self._evaluate_stop_cap(
                ticker=ticker,
                today=today,
                setup_type=intent.setup_type,
                stop_cap_mode=stop_cap_mode,
                entry_price=sizing_price,
                stop_price=stop_price,
            )
            if cap_decision.get("decision") == "block":
                self.runtime_debug["entry_blocked_stop_cap"] += 1
                self.blocked_lot_ids_today.add(lot_id)
                self._trace_setup_event(
                    "entry_rejected",
                    symbol=ticker,
                    setup_type=intent.setup_type,
                    setup_lot_id=lot_id,
                    trade_day=str(today),
                    entry_stage=stage_min,
                    reason_code=str(cap_decision.get("code", "STOP_CAP_BLOCKED")),
                    message="Stop cap hard block",
                    evidence=cap_decision.get("evidence", {}),
                )
                continue
            if cap_decision.get("decision") == "warn":
                self.runtime_debug["entry_warn_stop_cap"] += 1
                self._trace_setup_event(
                    "entry_warning",
                    symbol=ticker,
                    setup_type=intent.setup_type,
                    setup_lot_id=lot_id,
                    trade_day=str(today),
                    entry_stage=stage_min,
                    warning_code=str(cap_decision.get("code", "STOP_CAP_WARN")),
                    message="Stop cap warning",
                    evidence=cap_decision.get("evidence", {}),
                )

            qty = calc_position_size(
                equity=float(self.Portfolio.TotalPortfolioValue),
                entry_price=sizing_price,
                stop_price=stop_price,
                risk_per_trade=self.run_config.execution.risk_per_trade,
                current_positions=len(self.positions_by_lot.keys() | self.reserved_entry_lots),
                max_positions=self.run_config.execution.max_positions,
            )
            if qty <= 0:
                self.blocked_lot_ids_today.add(lot_id)
                self._trace_setup_event(
                    "entry_rejected",
                    symbol=ticker,
                    setup_type=intent.setup_type,
                    setup_lot_id=lot_id,
                    trade_day=str(today),
                    entry_stage=stage_min,
                    reason_code="ENTRY_QTY_ZERO",
                    message="Position sizing returned qty=0",
                    evidence={"trigger": trigger, "stop_price": stop_price},
                )
                continue

            leverage = 1.0
            margin_remaining = 0.0
            try:
                leverage = float(getattr(self.Securities[symbol], "Leverage", 1.0) or 1.0)
            except builtins.Exception:
                leverage = 1.0
            try:
                margin_remaining = float(self.Portfolio.MarginRemaining)
            except builtins.Exception:
                margin_remaining = 0.0

            self.runtime_debug["entry_qty_requested_total"] += int(qty)
            capped_qty = cap_qty_by_margin(
                requested_qty=qty,
                entry_price=sizing_price,
                leverage=leverage,
                margin_remaining=margin_remaining,
                reserved_margin=reserved_margin,
                margin_buffer_pct=self.run_config.execution.entry_margin_buffer_pct,
            )
            units = self._share_units(ticker, today)
            held = sum(pos.qty_open for _, pos in self._lots_for_symbol(ticker))
            # Do not let two outstanding scale-in orders spend the same single-name budget.
            if getattr(self.run_config.execution, "max_position_fraction", None) and any(
                key.startswith(f"{ticker}|") for key in self.reserved_entry_lots
            ):
                continue
            final_qty = limit_entry(
                min(int(qty), int(capped_qty)),
                units,
                sizing_price,
                stop_price,
                float(self.Portfolio.TotalPortfolioValue),
                held,
                self.run_config.execution,
            )
            margin_capped = capped_qty < int(qty)
            if margin_capped:
                self.runtime_debug["entry_qty_downsized_events"] += 1
            if final_qty <= 0:
                self.runtime_debug["entry_blocked_no_margin"] += 1
                self.blocked_lot_ids_today.add(lot_id)
                self._trace_setup_event(
                    "entry_rejected",
                    symbol=ticker,
                    setup_type=intent.setup_type,
                    setup_lot_id=lot_id,
                    trade_day=str(today),
                    entry_stage=stage_min,
                    reason_code="ENTRY_BLOCKED_NO_MARGIN" if not capped_qty else "ENTRY_RISK_LIMIT",
                    message="Insufficient margin or risk budget for a whole historical share",
                    evidence={
                        "trigger": trigger,
                        "requested_qty": int(qty),
                        "final_qty": int(final_qty),
                        "margin_remaining": margin_remaining,
                        "reserved_margin": reserved_margin,
                    },
                )
                continue
            self.runtime_debug["entry_qty_submitted_total"] += int(final_qty)
            reserved_margin += (sizing_price * float(final_qty)) / max(1.0, leverage)

            signal_ts = now_utc
            order_intent = OrderIntent(
                experiment_id=self.runtime_experiment_id,
                symbol=ticker,
                side="BUY",
                order_type="MARKET",
                signal_ts_utc=signal_ts,
                created_ts_utc=signal_ts,
                earliest_exec_ts_utc=signal_ts + self._intent_delay(),
                qty=final_qty,
                trigger_price=trigger,
                stop_price=stop_price,
                metadata={
                    "role": "entry",
                    "setup_type": intent.setup_type,
                    "setup_lot_id": lot_id,
                    "entry_stage": stage_min,
                    "stop_mode": stop_mode,
                    "stop_cap_mode": stop_cap_mode,
                    "trade_day": str(today),
                    "scan_day": str(intent.metadata.get("scan_day", "")),
                    "leakage_guard": "strict_t_plus_1",
                    "stop_price": stop_price,
                    "trailing_ma_days": self._trailing_ma_days_for_setup(intent.setup_type),
                    "rule_version": str(intent.metadata.get("rule_version", "")),
                    "sizing_price": sizing_price,
                    "qty_requested": int(qty),
                    "qty_final": int(final_qty),
                    "margin_capped": bool(margin_capped),
                },
            )
            self.order_queue.enqueue(order_intent)
            self.submitted_lot_ids.add(lot_id)
            self.reserved_entry_lots.add(lot_id)
            self.runtime_debug["order_intents_enqueued"] += 1
            self.runtime_debug["entry_orders_enqueued"] += 1
            self._trace_setup_event(
                "entry_submitted",
                symbol=ticker,
                setup_type=intent.setup_type,
                setup_lot_id=lot_id,
                trade_day=str(today),
                entry_stage=stage_min,
                trigger=trigger,
                sizing_price=sizing_price,
                stop_price=stop_price,
                qty=int(final_qty),
                margin_capped=bool(margin_capped),
                nominal_qty=final_qty // units,
                share_factor=units,
                **({"evidence": ep_gate["evidence"]} if ep_gate.get("evidence") else {}),
            )

    def OnData(self, data: Any) -> None:  # noqa: N802
        if not hasattr(self, "Time") or not hasattr(self, "UtcTime"):
            return

        now_est = self.Time
        now_utc = self.UtcTime
        if now_utc.tzinfo is None:
            now_utc = now_utc.replace(tzinfo=UTC)

        if self.current_day != now_est.date():
            self.current_day = now_est.date()
            self.pending_symbols.clear()
            self.blocked_lot_ids_today.clear()
            self.submitted_lot_ids.clear()
            self.opening_context_by_ticker.clear()
            self._sorted_intents_by_day = {
                k: v for k, v in self._sorted_intents_by_day.items() if k >= self.current_day
            }

        if getattr(self, "collect_opening_history", False):
            for ticker, symbol in self.symbol_map.items():
                if symbol in data.Bars and not getattr(data.Bars[symbol], "IsFillForward", False):
                    self._update_opening_context(ticker, data.Bars[symbol], now_est)
        self._process_exit_rules(data, now_est, now_utc)
        self._process_entry_rules(data, now_est, now_utc)

        ready_intents = []
        for queued in self.order_queue.pop_ready(now_utc):
            if (
                queued.metadata.get("role") == "entry"
                and queued.metadata.get("trade_day")
                and queued.metadata["trade_day"] != str(self.current_day)
            ):
                self.reserved_entry_lots.discard(queued.metadata.get("setup_lot_id", ""))
                continue
            # A slice for another symbol must never execute a stale fill.
            if hasattr(data, "Bars"):
                symbol = self.symbol_map.get(queued.symbol)
                if symbol not in data.Bars or getattr(data.Bars[symbol], "IsFillForward", False):
                    self.order_queue.enqueue(queued)
                    continue
            ready_intents.append(queued)
        if not self._is_regular_bar(now_est):
            defer_to = self._next_rth_open_utc(now_est)
            for intent in ready_intents:
                role = str(intent.metadata.get("role", "entry")).lower()
                allow_now = (
                    self._exit_session_scope == "full" if role == "exit" else self._order_session_scope == "full"
                )
                if allow_now:
                    self._submit_order_intent(intent, now_utc)
                    continue
                deferred = OrderIntent(
                    experiment_id=intent.experiment_id,
                    symbol=intent.symbol,
                    side=intent.side,
                    order_type=intent.order_type,
                    signal_ts_utc=intent.signal_ts_utc,
                    created_ts_utc=intent.created_ts_utc,
                    earliest_exec_ts_utc=defer_to,
                    qty=intent.qty,
                    trigger_price=intent.trigger_price,
                    limit_price=intent.limit_price,
                    stop_price=intent.stop_price,
                    metadata={**intent.metadata, "deferred_outside_rth": True},
                )
                self.order_queue.enqueue(deferred)
            return

        for intent in ready_intents:
            self._submit_order_intent(intent, now_utc)

        for ticker in {p.symbol for p in getattr(self, "positions_by_lot", {}).values()}:
            symbol = self.symbol_map[ticker]
            if symbol not in data.Bars or getattr(data.Bars[symbol], "IsFillForward", False):
                continue
            nav = float(self.Portfolio.TotalPortfolioValue)
            if nav <= 0:
                continue
            quantity = sum(p.qty_open for _, p in self._lots_for_symbol(ticker))
            weight = quantity * float(data.Bars[symbol].Close) / nav
            peaks = self.runtime_debug.setdefault("peak_position_fraction", {})
            peaks[ticker] = max(peaks.get(ticker, 0.0), weight)
            if now_est.hour * 60 + now_est.minute == self._session_end(now_est):
                self.runtime_debug.setdefault("closing_position_fraction", {}).setdefault(str(now_est.date()), {})[
                    ticker
                ] = weight

    def OnOrderEvent(self, orderEvent: Any) -> None:  # noqa: N802
        if not hasattr(self, "order_events"):
            self.order_events = []
        raw = snapshot_event(orderEvent, len(self.order_events) + 1, self.UtcTime)
        self.order_events.append(raw)
        if getattr(self, "_early_callbacks", None) is not None:
            self._early_callbacks.append(raw)
        else:
            self._book_order_event(raw)

    def _book_order_event(self, raw: dict[str, Any]) -> None:
        oid = raw["order_id"]
        status = raw["order_status"]
        meta = self.order_meta.get(oid)
        signed_qty = raw["fill_quantity"]
        terminal = status in {"invalid", "rejected", "canceled", "filled"}
        if signed_qty == 0:
            if meta and terminal:
                self._finish_order(meta, status)
            return

        issues = []
        if not meta:
            meta = self._untracked_order(oid)
            issues.append("untracked_order")
        elif meta.get("role") == "entry" and (
            _safe_float(meta.get("stop_price")) <= 0 or not meta.get("trailing_ma_days")
        ):
            issues.append("missing_entry_risk")
        side, role = ("BUY", "entry") if signed_qty > 0 else ("SELL", "exit")
        ticker = raw["symbol"] or meta.get("symbol", "")
        if side != meta.get("side", side) or role != meta.get("role", role) or ticker != meta.get("symbol", ticker):
            issues.append("intent_mismatch")
        if status not in {"partiallyfilled", "filled"}:
            issues.append("unexpected_fill_status")
        if not raw["order_event_id"]:
            issues.append("missing_order_event_id")
        if raw["fee"] is None or raw["fee_currency"] not in {"", "USD"}:
            issues.append("unverified_fee")

        qty = abs(signed_qty)
        units = self._share_units(
            ticker, datetime.fromisoformat(raw["event_ts_utc"]).astimezone(ZoneInfo("America/New_York")).date()
        )
        lot_id = str(meta.get("setup_lot_id", ""))
        slippage_bps = float(self.run_config.execution.slippage_bps)
        slip_per_share = getattr(self, "slippage_by_order", {}).get(oid)
        if slip_per_share is None and slippage_bps:
            issues.append("unverified_slippage")
        fill = {
            **raw,
            "experiment_id": self.runtime_experiment_id,
            "symbol": ticker,
            "side": side,
            "role": role,
            "setup_type": str(meta.get("setup_type", "unknown")),
            "setup_lot_id": lot_id,
            "entry_stage": int(meta.get("entry_stage", 0) or 0),
            "stop_mode": str(meta.get("stop_mode", "")),
            "stop_price": meta.get("stop_price"),
            "trailing_ma_days": meta.get("trailing_ma_days"),
            "scan_day": str(meta.get("scan_day", "")),
            "trade_day": str(meta.get("trade_day", "")),
            "intent_id": meta.get("intent_id"),
            "order_type": meta.get("order_type", "MARKET"),
            "order_tag": meta.get("order_tag", ""),
            "signal_ts_utc": utc_iso(meta.get("signal_ts_utc")),
            "submit_ts_utc": utc_iso(meta.get("submit_ts_utc")),
            "fill_ts_utc": raw["event_ts_utc"],
            "qty": qty,
            "nominal_qty": qty / units,
            "nominal_price": raw["fill_price"] * units,
            "share_factor": units,
            "slippage": (slip_per_share or 0.0) * qty,
            "slippage_bps": slippage_bps,
            "exit_reason": str(meta.get("exit_reason", "")),
            "leakage_guard": str(meta.get("leakage_guard", "strict_t_plus_1")),
            "rule_version": str(meta.get("rule_version", "")),
            "execution_issues": issues,
        }
        # Export the signed execution as received even when there is no matching
        # local position. The matcher accounts for any unmatched qty and fee.
        self.fill_events.append(fill)
        if not isinstance(qty, int):
            issues.append("non_integer_qty")
            return
        if not hasattr(self, "_seen_event_ids"):
            self._seen_event_ids = set()
        key = oid, raw["order_event_id"]
        if key[1] and key in self._seen_event_ids:
            issues.append("duplicate_order_event")
            return
        self._seen_event_ids.add(key)
        if "remaining_qty" in meta:
            if qty > meta["remaining_qty"]:
                issues.append("order_overfill")
            meta["remaining_qty"] = max(0, meta["remaining_qty"] - qty)
            if status == "filled" and meta["remaining_qty"]:
                issues.append("incomplete_order_quantity")

        if role == "exit":
            fill_day = datetime.fromisoformat(raw["event_ts_utc"]).astimezone(ZoneInfo("America/New_York")).date()
            consumed = self._apply_exit_fill(ticker, qty, meta, fill_day=fill_day)
            if consumed < qty:
                issues.append("local_position_underflow")
            if lot_id:
                self._release_exit_qty(lot_id, qty)
            self.runtime_debug["exit_fills"] += 1
        else:
            fill_time = datetime.fromisoformat(raw["event_ts_utc"]).astimezone(ZoneInfo("America/New_York"))
            self._apply_entry_fill(ticker, qty, raw["fill_price"], {**meta, "fill_day": fill_time.date()})
            self.runtime_debug["entry_fills"] += 1
            if lot_id and raw["fill_price"] <= float(meta.get("stop_price") or 0):
                self._queue_breached_stop(meta, qty, datetime.fromisoformat(raw["event_ts_utc"]))

        if terminal:
            self._finish_order(meta, status)

    def OnEndOfAlgorithm(self) -> None:  # noqa: N802
        results_dir = Path("/Lean/Results")
        results_dir.mkdir(parents=True, exist_ok=True)

        (results_dir / "lean_order_events_raw.json").write_text(
            json.dumps(self.order_events, indent=2, sort_keys=True), encoding="utf-8"
        )
        (results_dir / "lean_order_intents.json").write_text(
            json.dumps(list(self.order_intents.values()), indent=2, sort_keys=True, default=str), encoding="utf-8"
        )
        fills_sorted = sorted(self.fill_events, key=lambda fill: (fill["fill_ts_utc"], fill["event_seq"]))
        fills_path = results_dir / "lean_fills_raw.json"
        fills_path.write_text(json.dumps(fills_sorted, indent=2, sort_keys=True, default=str), encoding="utf-8")

        trades = build_trade_records_from_fills(fills_sorted, self.runtime_experiment_id)
        trades_path = results_dir / "lean_trades_raw.json"
        trades_path.write_text(json.dumps(trades, indent=2, sort_keys=True, default=str), encoding="utf-8")

        self.runtime_debug["local_positions_end"] = {
            ticker: sum(pos.qty_open for _, pos in self._lots_for_symbol(ticker))
            for ticker in {pos.symbol for pos in self.positions_by_lot.values()}
        }
        self.runtime_debug["lean_positions_end"] = {
            ticker: float(self.Portfolio[symbol].Quantity)
            for ticker, symbol in self.symbol_map.items()
            if self.Portfolio[symbol].Quantity
        }
        debug_path = results_dir / "lean_runtime_debug.json"
        debug_path.write_text(json.dumps(self.runtime_debug, indent=2, sort_keys=True), encoding="utf-8")

        daily_history_stats: dict[str, Any] = {}
        for _, hist in self.daily_history.items():
            if hist.empty:
                continue
            ticker = str(hist["ticker"].iloc[-1])
            daily_history_stats[ticker] = {
                "rows": int(len(hist)),
                "first_day": str(pd.to_datetime(hist["trading_day"]).dt.date.min()),
                "last_day": str(pd.to_datetime(hist["trading_day"]).dt.date.max()),
                "avg_volume": float(pd.to_numeric(hist["volume"], errors="coerce").mean()),
                "min_close": float(pd.to_numeric(hist["close"], errors="coerce").min()),
                "max_close": float(pd.to_numeric(hist["close"], errors="coerce").max()),
            }
        stats_path = results_dir / "lean_daily_history_stats.json"
        stats_path.write_text(json.dumps(daily_history_stats, indent=2, sort_keys=True), encoding="utf-8")

        setup_trace_path = results_dir / "setup_trace.json"
        setup_trace_path.write_text(
            json.dumps(self.setup_trace_events, indent=2, sort_keys=True, default=str), encoding="utf-8"
        )
