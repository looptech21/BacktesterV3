"""Shortlist WP9 reference cases on complete primary minutes, without running a strategy.

This is retrospective data selection, never an eligibility rule or a performance sample.
The first pass counts regular rows cheaply. The second requires every actual minute,
including the 63 prior sessions. Splits, ticker identity, risk and execution still
need the fixed-list checks in prepare_selected_minutes and validate_warmup.
"""

import argparse
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from backtester.analysis.minute_audit import NY
from backtester.analysis.sessions import regular_close_minute, us_equity_sessions
from backtester.engine.selected_minutes import RAW_MINUTES, sha256_file
from backtester.engine.strategies.episodic_pivot import opening_gap_pct
from backtester.io_utils import write_json

OUTPUT = Path(__file__).resolve().parents[1] / "outputs" / "validation"
HISTORY = 63
OPEN_MINUTE = 570
MINUTE_NS = 60_000_000_000


def _clock(month: pd.Period, days: list[date]) -> tuple[int, np.ndarray]:
    """UTC minute to regular minute number within this month, or -1 outside."""
    epoch = month.start_time.tz_localize("UTC").value // MINUTE_NS
    # The last after-hours trades in New York can fall on the following UTC day.
    slots = np.full((month.days_in_month + 1) * 1440, -1, dtype=np.int32)
    for i, day in enumerate(days):
        offset = pd.Timestamp(f"{day} 09:30", tz=NY).value // MINUTE_NS - epoch
        count = regular_close_minute(day) - OPEN_MINUTE
        slots[offset : offset + count] = i * 390 + np.arange(count)
    return epoch, slots


def _slots(batch, epoch, clock):
    ts = batch.column("timestamp")
    if ts.type.tz is None or ts.null_count:
        raise ValueError("Missing timezone or timestamp")
    ns = ts.cast(pa.timestamp("ns", tz="UTC")).cast("int64").to_numpy()
    minute = ns // MINUTE_NS - epoch
    if minute.min() < 0 or minute.max() >= len(clock) or (ns % MINUTE_NS).any():
        raise ValueError("Expected whole minutes inside the source month")
    return clock[minute]


def _possible_days(path, days, epoch, clock):
    # A duplicate can mask a gap in these counts. Check distinct minutes in pass two.
    with pq.ParquetFile(path, read_dictionary=["ticker"]) as parquet:
        table = parquet.read(columns=["ticker", "timestamp"]).unify_dictionaries()
    if not table.num_rows:
        return
    symbols = table["ticker"].chunk(0).dictionary
    stride = len(days) + 1
    counts = np.zeros(len(symbols) * stride, dtype=np.int64)
    for batch in table.to_batches(max_chunksize=262144):
        codes = batch.column("ticker").indices.to_numpy()
        day = _slots(batch, epoch, clock) // 390 + 1
        counts += np.bincount(codes * stride + day, minlength=len(counts))
    expected = np.array([regular_close_minute(day) - OPEN_MINUTE for day in days])
    dense = counts.reshape(-1, stride)[:, 1:] >= expected
    for i in np.flatnonzero(dense.any(axis=1)):
        yield symbols[int(i)].as_py(), dense[i]


def _summaries(path, symbols, days, offset, epoch, clock):
    chosen = pa.array(sorted(symbols))
    groups = []
    with pq.ParquetFile(path, read_dictionary=["ticker"]) as parquet:
        for batch in parquet.iter_batches(batch_size=262144):
            ticker = batch.column("ticker")
            keep = pc.is_in(ticker.dictionary, value_set=chosen)
            selected = batch.filter(pc.take(keep, ticker.indices))
            if selected.num_rows:
                slots = _slots(selected, epoch, clock)
                groups.append(selected.append_column("slot", pa.array(slots)).filter(slots >= 0))
    if not groups:
        return pd.DataFrame()
    frame = pa.Table.from_batches(groups).to_pandas().drop_duplicates().sort_values("slot")
    frame["day"] = offset + frame.slot // 390
    frame["early"] = frame.volume.where(frame.slot % 390 < 20, 0)
    grouped = frame.groupby(["ticker", "day"], observed=True)
    daily = grouped.agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        early=("early", "sum"),
        rows=("slot", "size"),
        unique=("slot", "nunique"),
    )
    expected = np.array([regular_close_minute(day) - OPEN_MINUTE for day in days])
    counts = expected[daily.index.get_level_values("day") - offset]
    return daily.loc[(daily.rows == counts) & (daily.unique == counts)]


def find_cases(sources: dict[pd.Period, Path]) -> dict:
    months = pd.period_range(min(sources), max(sources), freq="M")
    dates = us_equity_sessions(months[0].start_time.date(), months[-1].end_time.date())
    dense = defaultdict(lambda: np.zeros(len(dates), dtype=bool))
    inputs = []
    calendars = []
    for month in months:
        path = sources[month]
        days = list(us_equity_sessions(month.start_time.date(), month.end_time.date()))
        offset = dates.index(days[0])
        epoch, clock = _clock(month, days)
        calendars.append((path, days, offset, epoch, clock))
        inputs.append({"path": str(path.resolve()), "sha256": sha256_file(path)})
        for symbol, possible in _possible_days(path, days, epoch, clock):
            dense[symbol][offset : offset + len(days)] = possible
    needed = defaultdict(set)
    for symbol, mask in dense.items():
        cumulative = np.cumsum(np.r_[0, mask])
        starts = np.flatnonzero(cumulative[HISTORY + 1 :] - cumulative[: -HISTORY - 1] == HISTORY + 1)
        for start in starts:
            for d in dates[start : start + HISTORY + 1]:
                needed[(d.year, d.month)].add(symbol)
    frames = []
    for info, (path, days, offset, epoch, clock) in zip(inputs, calendars, strict=True):
        symbols = needed[days[0].year, days[0].month]
        if symbols:
            frames.append(_summaries(path, symbols, days, offset, epoch, clock))
        if sha256_file(path) != info["sha256"]:
            raise ValueError(f"Source changed while scanning {path}")
    report = {
        "scope": "Retrospective gap and volume candidates only",
        "inputs": inputs,
        "symbols": 0,
        "complete_windows": 0,
        "candidates": [],
    }
    if not frames:
        return report
    for symbol, frame in pd.concat(frames).groupby(level="ticker", observed=True):
        df = frame.droplevel("ticker").sort_index()
        complete = df.index.to_series().diff(HISTORY) == HISTORY
        report["symbols"] += int(complete.any())
        report["complete_windows"] += int(complete.sum())
        average = df.volume.rolling(20).mean().shift(1)
        adr = ((df.high - df.low) / df.close).rolling(21).mean().shift(1)
        for i in df.index[complete & (df.early >= average) & (average > 0)]:
            gap = opening_gap_pct(df.open.loc[i], df.close.loc[i - 1])
            if gap >= 10:
                report["candidates"].append(
                    {
                        "symbol": symbol,
                        "trade_day": dates[i],
                        "start": dates[i - HISTORY],
                        "gap_pct": gap,
                        "volume_ratio": df.early.loc[i] / average.loc[i],
                        "adr_pct": adr.loc[i] * 100,
                    }
                )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2015-01")
    parser.add_argument("--end", default="2025-07")
    parser.add_argument("--verified-copy", type=Path, help="Single replacement month for this read-only scan")
    parser.add_argument("--sha256", help="Expected original SHA-256 for the isolated copy")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(OUTPUT.resolve()):
        parser.error("Choose a new report under outputs/validation")
    months = pd.period_range(args.start, args.end, freq="M")
    sources = {m: RAW_MINUTES / f"ohlcv_{m}.parquet" for m in months}
    if not sources or bool(args.verified_copy) != bool(args.sha256):
        parser.error("Choose an ordered period and provide both copy and hash or neither")
    if args.verified_copy:
        matches = [m for m, p in sources.items() if p.name == args.verified_copy.name]
        if len(matches) != 1 or sha256_file(args.verified_copy) != args.sha256.lower():
            parser.error("Wrong month or hash for the separate copy")
        sources[matches[0]] = args.verified_copy
    report = find_cases(sources)
    write_json(output, report)
    print(report["symbols"], "symbols", report["complete_windows"], "windows", len(report["candidates"]), "cases")


if __name__ == "__main__":
    main()
