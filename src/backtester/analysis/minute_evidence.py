"""Forensic notes for missing or ambiguous raw minutes, never a replacement price feed."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

from backtester.analysis.minute_audit import NY, indexed_bars
from backtester.analysis.sessions import us_equity_sessions
from backtester.engine.selected_minutes import sha256_file


def _prepared_keys(root: Path, symbol: str, years: set[int], inputs: list[dict]) -> dict:
    """Keep availability per year. A missing file cannot demonstrate a missing bar."""
    keys = {}
    for timeframe in ("5m", "15m", "1h", "1d"):
        for year in sorted(years):
            path = root / "bars" / timeframe / f"symbol={symbol}" / f"year={year}.parquet"
            if not path.is_file():
                continue
            source = {"path": str(path.resolve()), "sha256": sha256_file(path)}
            if source not in inputs:
                inputs.append(source)
            frame = pd.read_parquet(path)
            if timeframe == "1d":
                if not frame.symbol.eq(symbol).all():
                    raise ValueError(f"Unexpected symbol in {path}")
                values = pd.to_datetime(frame.session_date).dt.date
            else:
                values = indexed_bars(frame, symbol).index
            keys[timeframe, year] = Counter(values)
    return keys


def _presence(ts: pd.Timestamp, keys: dict) -> dict:
    # The prepared hourly series starts at :30. Its final bar can span the regular close.
    hour = ts.floor("h") + pd.Timedelta(minutes=30)
    starts = {
        "5m": ts.floor("5min"),
        "15m": ts.floor("15min"),
        "1h": hour if ts >= hour else hour - pd.Timedelta(hours=1),
        "1d": ts.date(),
    }
    return {tf: keys[tf, ts.year][start] if (tf, ts.year) in keys else None for tf, start in starts.items()}


def _month_end(day: date) -> bool:
    end = (pd.Timestamp(day) + pd.offsets.MonthEnd(0)).date()
    return us_equity_sessions(day, end) == (day,)


def minute_evidence(
    symbol: str,
    info: dict,
    raw: pd.DataFrame,
    reference: pd.DataFrame | None,
    prepared_root: Path,
    inputs: list[dict],
    opening_date: date | None = None,
) -> dict:
    """Preserve both sources separately. Presence in a larger bar proves no minute value."""
    reasons = {}
    for interval in info["intervals"]:
        first = pd.Timestamp(interval["start_ny"])
        for ts in pd.date_range(first, periods=interval["minutes"], freq="min"):
            reasons[ts.tz_convert(NY)] = interval["reason"]
    for conflict in info["conflicts"]:
        if conflict["regular"]:
            reasons[pd.Timestamp(conflict["start_ny"]).tz_convert(NY)] = "conflict"
    if opening_date:
        for ts in pd.date_range(f"{opening_date} 09:30", periods=30, freq="min", tz=NY):
            reasons.setdefault(ts, "opening_sample")
    keys = _prepared_keys(prepared_root, symbol, {ts.year for ts in reasons}, inputs)
    rows = []
    for ts, reason in sorted(reasons.items()):
        other = reference.loc[ts].to_dict() if reference is not None and ts in reference.index else None
        rows.append(
            {
                "start_ny": ts.isoformat(),
                "reason": reason,
                "month_end": _month_end(ts.date()),
                "primary": raw.loc[[ts]].drop_duplicates().to_dict("records") if ts in raw.index else [],
                "reference": other,
                "prepared_bar_counts": _presence(ts, keys),
            }
        )
    return {
        "reference_available": reference is not None,
        "conflicts_last_session_of_month": sum(r["month_end"] and r["reason"] == "conflict" for r in rows),
        "minutes": rows,
    }
