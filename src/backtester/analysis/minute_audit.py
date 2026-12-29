"""Read-only reconciliation of start-labelled US equity minutes for fixed lists."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from backtester.analysis.sessions import regular_close_minute, us_equity_sessions

NY = "America/New_York"
MINUTE = pd.Timedelta(minutes=1)
OHLCV = ["open", "high", "low", "close", "volume"]


@dataclass(frozen=True)
class Halt:
    start: pd.Timestamp
    resume: pd.Timestamp
    reason: str


# NYSE MWCB Working Group report pp. 5–6, Eastern time. Only fully paused bars
# are excused. Keep both partial boundary minutes and all contradictory trades.
MARKET_HALTS = tuple(
    Halt(pd.Timestamp(start, tz=NY), pd.Timestamp(start, tz=NY) + pd.Timedelta(minutes=15), "MWCB-L1")
    for start in ("2020-03-09 09:34:13", "2020-03-12 09:35:44", "2020-03-16 09:30:01", "2020-03-18 12:56:17")
)


def read_halts(path: Path, symbols: list[str]) -> dict[str, list[Halt]]:
    """Quant-Lodge CSV. Only actual trading resumption can explain a closed interval."""
    result = {symbol: [] for symbol in symbols}
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        required = {"symbol", "halt_date", "halt_time", "resume_date", "resume_trade_time", "reason_code"}
        if not required.issubset(rows.fieldnames or []):
            raise ValueError("Missing trading halt columns")
        for row in rows:
            symbol = row["symbol"]
            if (symbol not in result and symbol != "*") or not row["resume_trade_time"] or not row["resume_date"]:
                continue
            start = pd.Timestamp(f"{row['halt_date']} {row['halt_time']}", tz=NY)
            resume = pd.Timestamp(f"{row['resume_date']} {row['resume_trade_time']}", tz=NY)
            if not row["halt_time"] or not row["halt_date"] or not start < resume:
                raise ValueError(f"Invalid halt interval for {symbol}")
            for ticker in result if symbol == "*" else [symbol]:
                result[ticker].append(Halt(start, resume, row["reason_code"]))
    return result


def regular_minutes(start: date, end: date) -> pd.DatetimeIndex:
    """Expected interval starts in UTC including half-days and whole missing sessions."""
    days = us_equity_sessions(start, end)
    if not days:
        raise ValueError("No regular trading session in period")
    sessions = [
        pd.date_range(f"{day} 09:30", periods=regular_close_minute(day) - 570, freq="min", tz=NY) for day in days
    ]
    return sessions[0].append(sessions[1:]).tz_convert("UTC")


def indexed_bars(frame: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Check time and value semantics without discarding duplicates."""
    if not frame.symbol.eq(symbol).all() or frame.symbol.isna().any():
        raise ValueError(f"Wrong symbol for {symbol}")
    ts = frame.ts_utc
    if ts.dt.tz is None or ts.isna().any() or not ts.dt.floor("min").eq(ts).all():
        raise ValueError(f"Expected timezone-aware whole minutes for {symbol}")
    values = frame[OHLCV].astype(float)
    if (
        not np.isfinite(values).all().all()
        or (values.low <= 0).any()
        or (values.volume < 0).any()
        or (values.high < values[["open", "close"]].max(axis=1)).any()
        or (values.low > values[["open", "close"]].min(axis=1)).any()
    ):
        raise ValueError(f"Invalid OHLCV for {symbol}")
    values.index = pd.DatetimeIndex(ts.dt.tz_convert("UTC"))
    return values.sort_index(kind="stable")


def read_reference(path: Path, symbol: str, start: date, end: date) -> pd.DataFrame:
    """Read a separate per-symbol Parquet file, e.g. Syncster stock bars."""
    frame = pd.read_parquet(path, columns=["symbol", "ts", *OHLCV]).rename(columns={"ts": "ts_utc"})
    if frame.ts_utc.dt.tz is None or frame.ts_utc.isna().any():
        raise ValueError("Missing timestamp or timezone in reference")
    lower, upper = pd.Timestamp(start, tz=NY), pd.Timestamp(end + timedelta(days=1), tz=NY)
    bars = indexed_bars(frame.loc[frame.ts_utc.between(lower, upper, inclusive="left")], symbol)
    if bars.empty or not bars.index.is_unique:
        raise ValueError(f"Empty or duplicate reference for {symbol}")
    return bars


def _gap_intervals(times: pd.DatetimeIndex, labels: pd.Series) -> list[dict]:
    gaps = []
    for ts, label in zip(times, labels, strict=True):
        if not gaps or ts != gaps[-1]["end"] or label != gaps[-1]["reason"]:
            gaps.append({"start": ts, "end": ts, "minutes": 0, "reason": label})
        gaps[-1]["minutes"] += 1
        gaps[-1]["end"] = ts + MINUTE
    return [
        {
            "start_ny": g["start"].tz_convert(NY).isoformat(),
            "end_exclusive_ny": g["end"].tz_convert(NY).isoformat(),
            "minutes": g["minutes"],
            "reason": g["reason"],
        }
        for g in gaps
    ]


def _opening_highs(raw: pd.DataFrame, reference: pd.DataFrame, grid: pd.DatetimeIndex) -> dict:
    """Compare raw thresholds on fully observed days, before any strategy filters or orders."""
    highs = pd.DataFrame({"primary": raw.high.reindex(grid), "other": reference.high.reindex(grid)})
    counts = {n: {"different_high": 0, "different_first_cross": 0, "one_sided_cross": 0} for n in (1, 5, 60)}
    complete = 0
    for _, day in highs.groupby(grid.tz_convert(NY).date):
        if day.isna().any().any() or len(day) <= 60:
            continue
        complete += 1
        # Same four decimal places as the LEAN trade ZIP. A tie does not trigger.
        scaled = np.rint(day.to_numpy() * 10000)
        for n, stats in counts.items():
            level = scaled[:n].max(axis=0)
            crossed = scaled[n:] > level
            first = np.where(crossed.any(axis=0), crossed.argmax(axis=0), -1)
            stats["different_high"] += int(level[0] != level[1])
            stats["different_first_cross"] += int(first[0] != first[1])
            stats["one_sided_cross"] += int((first[0] == -1) != (first[1] == -1))
    return {"complete_sessions": complete, "windows": {str(n): stats for n, stats in counts.items()}}


def audit_symbol(
    raw: pd.DataFrame, grid: pd.DatetimeIndex, halts: list[Halt], reference: pd.DataFrame | None = None
) -> dict:
    """Count missing starts separately from ambiguous prices. Never pick a winning row."""
    unique = raw.reset_index(names="ts_utc").drop_duplicates().set_index("ts_utc")
    duplicated = unique.index.duplicated(keep=False)
    conflicts = []
    for ts, rows in unique[duplicated].groupby(level=0):
        other = reference.loc[ts] if reference is not None and ts in reference.index else None
        conflicts.append(
            {
                "start_ny": ts.tz_convert(NY).isoformat(),
                "regular": ts in grid,
                "candidates": rows.to_dict("records"),
                "reference": other.to_dict() if other is not None else None,
                "exact_matches": int(rows.eq(other).all(axis=1).sum()) if other is not None else None,
            }
        )

    paused = pd.Series(False, index=grid)
    events = []
    for halt in dict.fromkeys([*MARKET_HALTS, *halts]):
        full = (grid >= halt.start) & (grid + MINUTE <= halt.resume)
        if full.any():
            paused |= full
            events.append(
                {"start_ny": halt.start.isoformat(), "resume_ny": halt.resume.isoformat(), "code": halt.reason}
            )
    missing = grid.difference(unique.index)
    reasons = pd.Series("unresolved", index=missing)
    reasons.loc[paused.loc[missing]] = "halt"
    result = {
        "expected": len(grid),
        "observed": len(grid) - len(missing),
        "identical_rows_removed": len(raw) - len(unique),
        "conflicting_rth": sum(c["regular"] for c in conflicts),
        "conflicting_outside_rth": sum(not c["regular"] for c in conflicts),
        "conflicts": conflicts,
        "halts": events,
        "raw_during_halt": int(paused.index[paused].isin(unique.index).sum()),
        "missing": len(missing),
    }
    if reference is not None:
        available = reference.index[reference.volume > 0]
        reasons.loc[missing.isin(available)] = "reference_trade"
        reasons.loc[missing.isin(available) & paused.loc[missing]] = "contradiction"
        unambiguous = unique.loc[~duplicated]
        common = grid.intersection(unambiguous.index).intersection(reference.index)
        equal = unambiguous.loc[common].eq(reference.loc[common])
        result["comparison"] = {
            "reference_missing": len(grid.difference(reference.index)),
            "reference_during_halt": int(paused.index[paused].isin(reference.index).sum()),
            "common_unambiguous": len(common),
            "same_ohlcv": int(equal.all(axis=1).sum()),
            "same_by_column": equal.sum().to_dict(),
            "opening_highs": _opening_highs(unambiguous, reference, grid),
            "volume_in_raw_gaps": float(reference.loc[reasons.index[reasons == "reference_trade"], "volume"].sum()),
        }
    result["missing_by_reason"] = reasons.value_counts().to_dict()
    result["intervals"] = _gap_intervals(missing, reasons)
    return result


def paired_reference(
    raw: pd.DataFrame, reference: pd.DataFrame, grid: pd.DatetimeIndex, halts: list[Halt]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hold every reference OHLCV value fixed and vary only the missing timestamps."""
    if not raw.index.is_unique or not reference.index.is_unique or not raw.index.isin(grid).all():
        raise ValueError("Require unique intervals and regular-only primary data")
    audit = audit_symbol(raw, grid, halts, reference)
    comparison = audit["comparison"]
    if (
        audit["raw_during_halt"]
        or comparison["reference_during_halt"]
        or comparison["reference_missing"] != audit["missing_by_reason"].get("halt", 0)
        or set(audit["missing_by_reason"]) - {"halt", "reference_trade"}
    ):
        raise ValueError("Unresolved minutes or conflicting halt evidence in paired test")
    full = reference.loc[grid.intersection(reference.index)]
    return full, full.loc[raw.index].copy()


def exposed_minutes(fills: list[dict], times: pd.DatetimeIndex, symbol: str) -> list[str]:
    """Net long exposure at the start of an absent bar, including fills at that instant."""
    events = sorted((pd.Timestamp(f["fill_ts_utc"]), f["fill_quantity"]) for f in fills if f["symbol"] == symbol)
    held = []
    qty = cursor = 0
    for start in times.sort_values():
        while cursor < len(events) and events[cursor][0] <= start:
            qty += events[cursor][1]
            cursor += 1
        if qty:
            held.append(start.isoformat())
    return held
