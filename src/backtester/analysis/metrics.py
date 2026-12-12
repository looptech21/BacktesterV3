"""Realized positions and independently marked daily LEAN portfolio performance."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from statistics import fmean, stdev
from typing import Any
from zoneinfo import ZoneInfo

from backtester.analysis.sessions import regular_close_minute, us_equity_sessions
from backtester.config import RunConfig
from backtester.io_utils import read_json

NY = ZoneInfo("America/New_York")
METHOD = "lean_daily_equity_v1"
ANNUAL_SESSIONS = 252
Row = dict[str, Any]


def _drawdown(equity: list[float], initial_cash: float) -> tuple[float, float]:
    peak = initial_cash
    maximum = fraction = 0.0
    for value in equity:
        peak = max(peak, value)
        maximum = max(maximum, peak - value)
        if peak > 0:
            fraction = max(fraction, (peak - value) / peak)
    return maximum, fraction


def _outcomes(results: list[float]) -> Row:
    gains = [p for p in results if p > 0]
    losses = -math.fsum(p for p in results if p < 0)
    return {
        "avg_pnl": fmean(results) if results else None,
        "win_rate": len(gains) / len(results) if results else None,
        "profit_factor": math.fsum(gains) / losses if losses else None,
        "profit_factor_status": "defined" if losses else ("no_losses" if results else "no_closed_positions"),
    }


def compute_metrics_from_trades(
    trades: list[Row],
    *,
    initial_cash: float = 100_000.0,
    risk_free_rate: float = 0.0,
) -> Row:
    """Compatibility view of closed lots. Trade rows alone cannot establish daily returns."""
    pnl = [float(t.get("pnl_net", t.get("pnl", 0))) for t in trades]
    curve: list[float] = []
    for amount in pnl:
        curve.append((curve[-1] if curve else 0.0) + amount)
    dd, pct = _drawdown([initial_cash + p for p in curve], initial_cash)
    return {
        **_outcomes(pnl),
        "num_trades": len(trades),
        "num_trades_closed": len(trades),
        "starting_balance": initial_cash,
        "gross_pnl": math.fsum(float(t.get("pnl_gross", t.get("pnl", 0))) for t in trades),
        "net_pnl": math.fsum(pnl),
        "max_drawdown": dd,
        "max_drawdown_pct": pct,
        "equity_curve": curve,
        "sharpe": None,
        "cagr": None,
        "quality_status": "unverified",
    }


def _daily_marks(run_dir: Path, start: date, end: date, initial: float) -> dict[str, float]:
    """Sample Strategy Equity OHLC closes in LEAN's New York algorithm timezone.

    Midnight is the previous day's closing observation. In particular a Saturday
    midnight sample is Friday's mark. The final sample can be at session end.
    Never promote an intraday sample or a premarket open to an end-of-day value.
    """
    report = read_json(run_dir / "QM_MVP.json")
    values = report["charts"]["Strategy Equity"]["series"]["Equity"]["values"]
    marks: dict[str, float] = {}
    for point in values:
        if not isinstance(point, list) or len(point) not in (2, 5):
            raise ValueError("Invalid LEAN equity observation")
        ts = datetime.fromtimestamp(point[0], NY)
        value = float(point[-1])
        if not math.isfinite(value):
            raise ValueError("Non-finite LEAN equity")
        day = ts.date()
        if ts.time() == time.min:
            if day == start and abs(value - initial) > 0.01:
                raise ValueError("LEAN starting equity differs from configured capital")
            day -= timedelta(days=1)
        elif day != end or ts.hour * 60 + ts.minute < regular_close_minute(day):
            continue
        if start <= day <= end:
            marks[day.isoformat()] = value
    return marks


def _trade_metrics(trades: list[Row], fills: list[Row], initial: float) -> Row:
    """One position per entry order including all its partial fills and exits."""
    entries = [f for f in fills if f["role"] == "entry"]
    exits = [f for f in fills if f["role"] == "exit"]
    remaining: Counter[int] = Counter()
    by_entry: dict[int, list[float]] = defaultdict(list)
    partial_exits: set[tuple[int, int]] = set()
    for entry in entries:
        remaining[entry["order_id"]] += entry["qty"]
    for lot in trades:
        key = lot["entry_order_id"]
        remaining[key] -= lot["qty"]
        by_entry[key].append(float(lot["pnl_net"]))
        pair = (key, lot["exit_order_id"])
        if remaining[key] > 0:
            partial_exits.add(pair)
        else:
            partial_exits.discard(pair)
    closed = [math.fsum(pnl) for key, pnl in by_entry.items() if remaining[key] == 0]
    gross = math.fsum(float(t.get("pnl_gross", t["pnl_net"])) for t in trades)
    net = math.fsum(float(t["pnl_net"]) for t in trades)
    fees = math.fsum(f.get("fee", 0) for f in fills)
    volume = math.fsum(f["qty"] * f.get("fill_price", 0) for f in fills)
    return {
        **_outcomes(closed),
        "num_fills": len(fills),
        "num_entry_fills": len(entries),
        "num_exit_fills": len(exits),
        "num_entry_orders": len({f["order_id"] for f in entries}),
        "num_exit_orders": len({f["order_id"] for f in exits}),
        "num_partial_exits": len({exit_id for _, exit_id in partial_exits}),
        "num_closed_lots": len(trades),
        "num_trades": len(trades),  # Historical alias for matched rows.
        "num_trades_closed": len(trades),
        "num_closed_positions": len(closed),
        "num_open_positions": sum(q > 0 for q in remaining.values()),
        "open_qty": sum(remaining.values()),
        "small_sample": len(closed) < 30,
        "gross_pnl": gross,
        "net_pnl": net,
        "fees": fees,
        "slippage": math.fsum(f.get("slippage", 0) for f in fills),
        "turnover": volume / initial if initial > 0 else None,
    }


def _fill_time(fill: Row) -> datetime:
    ts = datetime.fromisoformat(fill["fill_ts_utc"])
    return (ts if ts.tzinfo else ts.replace(tzinfo=UTC)).astimezone(NY)


def compute_run_metrics(
    trades: list[Row],
    *,
    fills: list[Row],
    run_dir: Path,
    config: RunConfig,
    setup_decisions: list[Row] | None = None,
    source_sessions: Iterable[str] | None = None,
) -> Row:
    """Measure the configured period, with missing observations explicitly unavailable.

    Return and drawdown use independently marked LEAN equity, including open
    positions. Costs are already reflected in execution prices and portfolio
    equity. Entry-order statistics include fully exited positions only.
    """
    initial = float(config.execution.initial_cash)
    start, end = config.period.start_date, config.period.end_date
    days = [d.isoformat() for d in us_equity_sessions(start, end)]
    problems: list[str] = []
    try:
        # LEAN ends the series on Friday when the requested end falls on a weekend.
        last_session = date.fromisoformat(days[-1]) if days else end
        marks = _daily_marks(run_dir, start, last_session, initial)
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        problems.append(f"Cannot load LEAN daily equity ({exc})")
        marks = {}
    missing = [d for d in days if d not in marks]
    if missing or not days:
        problems.append(f"LEAN daily equity available for {len(days) - len(missing)} of {len(days)} sessions")
    sources = set(source_sessions) if source_sessions is not None else None
    missing_sources = sorted(set(days) - sources) if sources is not None else None
    if sources is None:
        problems.append("Source session coverage unknown")
    elif missing_sources:
        problems.append(f"Missing market prices on {len(missing_sources)} sessions")
    if initial <= 0 or not math.isfinite(initial):
        problems.append("Invalid starting cash")
    fill_times = [_fill_time(f) for f in fills]
    fill_days = {ts.date().isoformat() for ts in fill_times}
    if fill_days - set(days):
        problems.append("Execution outside the configured sessions")
    setup_keys = {(r.get("symbol"), r.get("trade_day"), r.get("setup_type")) for r in setup_decisions or []}
    taken_keys = {
        (r.get("symbol"), r.get("trade_day"), r.get("setup_type"))
        for r in setup_decisions or []
        if r["status"] == "taken"
    }
    results = _trade_metrics(trades, fills, initial)
    results.update(
        {
            "portfolio_method": METHOD,
            "valuation": "LEAN Strategy Equity at next midnight New York, final session at run end",
            "starting_balance": initial,
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "first_fill_utc": min(fill_times).astimezone(UTC).isoformat() if fills else None,
            "last_fill_utc": max(fill_times).astimezone(UTC).isoformat() if fills else None,
            "annual_sessions": ANNUAL_SESSIONS,
            "risk_free_rate": 0.0,
            "sessions_without_fills": len((set(days) & sources) - fill_days) if sources is not None else None,
            "missing_source_sessions": missing_sources,
            "missing_equity_sessions": missing,
            "num_entry_windows": len(setup_decisions or []),
            "num_setups": len(setup_keys),
            "num_setups_taken": len(taken_keys),
            "equity_dates": days,
            "equity_curve": [marks.get(d) for d in days],
            "portfolio_net_pnl": None,
            "total_return": None,
            "unrealized_net_pnl": None,
            "max_drawdown": None,
            "max_drawdown_pct": None,
            "cagr": None,
            "sharpe": None,
            "exposure": None,
            "comparison_basis": {
                "universe": config.universe.tickers,
                "feed": config.data.lean_feed_scope,
                "source": str(config.data.parquet_root),
                "splits": config.data.split_adjustment_mode,
                "commission": config.execution.commission_per_share,
                "minimum_fee": config.execution.min_commission,
                "slippage_bps": config.execution.slippage_bps,
            },
        }
    )
    if days and not missing and initial > 0:
        equity = [marks[d] for d in days]
        results["portfolio_net_pnl"] = equity[-1] - initial
        results["total_return"] = equity[-1] / initial - 1
        residual = results["portfolio_net_pnl"] - results["net_pnl"]
        if results["num_open_positions"]:
            results["unrealized_net_pnl"] = residual
        elif abs(residual) > 0.011:
            problems.append(f"Flat portfolio differs from realized PnL by {residual:.2f} USD")
        else:
            results["unrealized_net_pnl"] = 0.0
        results["max_drawdown"], results["max_drawdown_pct"] = _drawdown(equity, initial)
        if min(equity) > 0:
            returns = [v / p - 1 for v, p in zip(equity, [initial, *equity[:-1]], strict=True)]
            if len(returns) > 1 and (volatility := stdev(returns)) > 1e-14:
                results["sharpe"] = fmean(returns) / volatility * math.sqrt(ANNUAL_SESSIONS)
            try:
                results["cagr"] = (equity[-1] / initial) ** (365.25 / ((end - start).days + 1)) - 1
            except OverflowError:
                problems.append("Annualized growth exceeds numeric range")
            # Long-only equity minus cash is the marked value of holdings.
            cash_changes: dict[str, float] = defaultdict(float)
            for f, ts in zip(fills, fill_times, strict=True):
                signed = -1 if f["role"] == "entry" else 1
                cash_changes[ts.date().isoformat()] += signed * f["qty"] * f.get("fill_price", 0) - f.get("fee", 0)
            cash = initial
            invested = []
            for day in days:
                cash += cash_changes[day]
                invested.append((marks[day] - cash) / marks[day])
            results["exposure"] = fmean(invested)
        else:
            problems.append("Non-positive portfolio value")
    results["portfolio_status"] = "incomplete" if problems else "complete"
    results["portfolio_reasons"] = problems
    return results
