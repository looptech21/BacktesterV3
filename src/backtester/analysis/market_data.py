"""Coverage of actual exchange intervals. All presentation times are New York time."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from typing import Any

import pandas as pd

from backtester.analysis.minute_audit import MARKET_HALTS, Halt
from backtester.analysis.sessions import regular_close_minute, us_equity_sessions
from backtester.config import RunConfig, SetupsConfig
from backtester.engine.strategies.formation import HISTORY

OPEN = 570
WINDOWS = (1, 5, 20, 30, 60)


def history_sessions(config: RunConfig) -> int:
    return setup_history_sessions(config.setups)


def setup_history_sessions(setups: SetupsConfig) -> int:
    """Full lookbacks, including the close preceding the first true range."""
    lengths = [0]
    cb, ep = setups.common_breakout, setups.episodic_pivot
    if cb.enabled and cb.formation_profile != "legacy":
        lengths.extend([HISTORY, cb.trailing_ma_days])
    elif cb.enabled and cb.breakout_level_mode == "high_20":
        lengths.extend([21, cb.trailing_ma_days])
    elif cb.enabled:
        lengths.extend([cb.consolidation_max_days + max(5, cb.impulse_lookback_days), cb.trailing_ma_days])
        if cb.require_ma_alignment:
            lengths.extend(cb.ma_alignment_periods)
            if cb.ma_alignment_mode == "rising_contact":
                # The earliest consolidation candle needs its own complete moving average.
                lengths.append(max(cb.ma_alignment_periods) + max(1, cb.consolidation_max_days - 1))
        if cb.min_3m_return_pct is not None:
            lengths.append(63)
    if ep.enabled:
        lengths.extend([30, ep.trailing_ma_days, 63 if ep.max_prior_runup_pct is not None else 0])
    for setup in (cb, ep):
        if setup.enabled:
            lengths.extend([setup.adr_period, setup.atr_period + 1])
    return max(lengths)


def history_dates(start: date, required: int) -> tuple[date, ...]:
    if not required:
        return ()
    days = max(30, required * 2)
    lower = max(date(2015, 1, 1), start - timedelta(days=min(days, start.toordinal() - 1)))
    if lower >= start:
        return ()
    sessions = us_equity_sessions(lower, start - timedelta(days=1))
    return sessions[-required:]


def clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _intervals(minutes: set[int]) -> list[str]:
    result = []
    remaining = sorted(minutes)
    for index, minute in enumerate(remaining):
        if index == 0 or minute > remaining[index - 1] + 1:
            start = minute
        if index + 1 == len(remaining) or minute + 1 != remaining[index + 1]:
            result.append(f"{clock(start)}-{clock(minute + 1)}")
    return result


def session_row(
    day: date, starts: set[int], step: int, halts: list[Halt], *, pre: int = 0, post: int = 0
) -> dict[str, Any]:
    """Only whole regular bars count. A documented halt excuses only full minutes."""
    close = regular_close_minute(day)
    observed = {m for first in starts if OPEN <= first <= close - step for m in range(first, first + step)}
    missing = set(range(OPEN, close)) - observed
    paused = set()
    for halt in (*MARKET_HALTS, *halts):
        if halt.start.date() <= day <= halt.resume.date():
            midnight = pd.Timestamp(day, tz="America/New_York")
            begin = max(OPEN, int((halt.start.ceil("min") - midnight).total_seconds() // 60))
            end = min(close, int((halt.resume - midnight).total_seconds() // 60))
            paused.update(range(begin, end))
    unresolved = missing - paused
    return {
        "date": day.isoformat(),
        "expected_minutes": close - OPEN,
        "regular_bars": len(starts),
        "premarket_bars": pre,
        "postmarket_bars": post,
        "missing_minutes": len(missing),
        "halt_minutes": len(missing & paused),
        "halt_conflicts": sum(set(range(m, m + step)) <= paused for m in starts) if paused else 0,
        "unresolved_minutes": len(unresolved),
        "gaps": _intervals(unresolved),
        "halts": _intervals(missing & paused),
        "opening": {str(w): None if w % step else set(range(OPEN, OPEN + w, step)).issubset(starts) for w in WINDOWS},
    }


def coverage_by_day(bars: pd.DataFrame, sessions: tuple[date, ...], step: int, halts: list[Halt]) -> list[dict]:
    """Index is the local interval start, including any extended-hours observations."""
    counts: dict[date, list[int]] = {}
    regular: dict[date, set[int]] = {}
    flags = bars["regular"] if "regular" in bars else [True] * len(bars)
    for ts, enabled in zip(bars.index, flags, strict=True):
        minute = ts.hour * 60 + ts.minute
        counts.setdefault(ts.date(), []).append(minute)
        if enabled:
            regular.setdefault(ts.date(), set()).add(minute)
    rows = []
    for day in sessions:
        minutes = counts.get(day, [])
        close = regular_close_minute(day)
        starts = {m for m in regular.get(day, ()) if m >= OPEN and m + step <= close}
        rows.append(
            session_row(
                day,
                starts,
                step,
                halts,
                pre=sum(m + step <= OPEN for m in minutes),
                post=sum(m >= close for m in minutes),
            )
        )
    return rows


def coverage_csv(symbols: dict[str, dict]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    headers = (
        "date",
        "phase",
        "expected_minutes",
        "regular_bars",
        "premarket_bars",
        "postmarket_bars",
        "missing_minutes",
        "halt_minutes",
        "unresolved_minutes",
        "halt_conflicts",
        "conflicts",
    )
    writer.writerow(["symbol", *headers, "gaps_ny", "halts_ny", *(f"opening_{w}m" for w in WINDOWS)])
    for symbol, info in symbols.items():
        for row in info.get("days", []):
            writer.writerow(
                [
                    symbol,
                    *(row.get(key, "") for key in headers),
                    " ".join(row["gaps"]),
                    " ".join(row["halts"]),
                    *(row["opening"][str(w)] for w in WINDOWS),
                ]
            )
    return output.getvalue()
