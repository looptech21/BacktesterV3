"""Build a private one-minute feed from an explicit basket of raw monthly files.

No annual membership, price or liquidity test is applied. This preserves the
selected histories, without claiming an unbiased historical universe.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from backtester.analysis.sessions import regular_close_minute
from backtester.engine.split_adjustments import load_split_events
from backtester.paths import DATA_ROOT, SPLIT_EVENTS_FILE, is_frozen_dataset_path

RAW_MINUTES = DATA_ROOT / "OHLCV-1m_from_2015" / "data"


def sha256_file(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _read_month(source: Path, selected: list[str], start: date, end: date) -> pd.DataFrame:
    # The monthly files can contain tens of millions of records, with symbols
    # interleaved across all row groups. Keep only the requested rows in memory.
    chunks = []
    columns = ["timestamp", "ticker", "open", "high", "low", "close", "volume"]
    with pq.ParquetFile(source) as parquet:
        symbols = pa.array(selected, type=parquet.schema_arrow.field("ticker").type)
        for batch in parquet.iter_batches(columns=columns, batch_size=65536):
            rows = batch.filter(pc.is_in(batch.column("ticker"), value_set=symbols))
            if rows.num_rows:
                chunks.append(rows)
    if not chunks:
        return pd.DataFrame()
    frame = pa.Table.from_batches(chunks).to_pandas().rename(columns={"timestamp": "ts_utc", "ticker": "symbol"})
    if frame.ts_utc.dt.tz is None or frame.ts_utc.isna().any():
        raise ValueError(f"Missing timestamp or timezone in {source}")
    local = frame.ts_utc.dt.tz_convert("America/New_York")
    frame["session_date"] = local.dt.date
    minute = local.dt.hour * 60 + local.dt.minute
    frame["is_rth"] = (minute >= 570) & (minute < frame.session_date.map(regular_close_minute))
    return frame.loc[frame.session_date.between(start, end)]


def selected_symbols(symbols: list[str], start: date, end: date) -> list[str]:
    selected = sorted({symbol.strip().upper() for symbol in symbols})
    if not selected or not all(re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", symbol) for symbol in selected):
        raise ValueError("Specify a fixed list of stock symbols")
    if end < start:
        raise ValueError("End date precedes start date")
    return selected


def read_selected_minutes(
    selected: list[str], start: date, end: date, raw_root: Path = RAW_MINUTES
) -> tuple[pd.DataFrame, list[dict]]:
    """Keep conflicting rows for review before applying any extraction policy."""
    sources = [raw_root / f"ohlcv_{month}.parquet" for month in pd.period_range(start, end, freq="M")]
    for source in sources:
        if not source.is_file():
            raise FileNotFoundError(source)

    inputs = []
    frames = []
    for source in sources:
        before = source.stat()
        frame = _read_month(source, selected, start, end)
        inputs.append({"path": str(source.resolve()), "sha256": sha256_file(source), "rows_selected": len(frame)})
        after = source.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(f"Source changed during extraction: {source}")
        if not frame.empty:
            frames.append(frame)
    if not frames:
        raise ValueError("No raw minute bars for the selected symbols and period")

    data = pd.concat(frames, ignore_index=True).sort_values(["symbol", "ts_utc"])
    return data, inputs


def prepare_selected_minutes(
    *,
    symbols: list[str],
    start: date,
    end: date,
    output: Path,
    raw_root: Path = RAW_MINUTES,
    split_events_file: Path = SPLIT_EVENTS_FILE,
    rth_only: bool = False,
) -> dict:
    """Extract only the selected symbols. Refuse periods spanning known splits."""
    selected = selected_symbols(symbols, start, end)
    if output.exists():
        raise FileExistsError(output)
    if output.resolve().is_relative_to(raw_root.resolve()) or is_frozen_dataset_path(output):
        raise ValueError("Output must be separate from market data")

    events = load_split_events(split_events_file, tickers=set(selected), end_date=end)
    for symbol, splits in events.items():
        if any(event.ex_date >= start for event in splits):
            raise ValueError(f"Known split in raw period for {symbol}. Choose a split-free interval.")
    data, inputs = read_selected_minutes(selected, start, end, raw_root)
    keys = ["symbol", "ts_utc"]
    excluded = []
    if rth_only:
        outside = data[~data.is_rth]
        duplicates = outside[outside.duplicated(keys, keep=False)]
        excluded = [
            {
                "symbol": ticker,
                "timestamp": ts.isoformat(),
                "rows": len(group),
                "conflicting": len(group.drop_duplicates()) > 1,
            }
            for (ticker, ts), group in duplicates.groupby(keys)
        ]
        data = data[data.is_rth]
    absent = set(selected).difference(data.symbol)
    if absent:
        raise ValueError(f"Missing raw prices for {sorted(absent)}")
    identical = int(data.duplicated().sum())
    data = data.drop_duplicates()
    conflicts = data[data.duplicated(keys)]
    if not conflicts.empty:
        examples = ", ".join(f"{row.symbol} {row.ts_utc.isoformat()}" for row in conflicts.head(25).itertuples())
        raise ValueError(f"Conflicting raw minute timestamps ({len(conflicts)}): {examples}")
    output.mkdir(parents=True, exist_ok=False)
    paths = []
    for (ticker, year), group in data.groupby(["symbol", data.session_date.map(lambda day: day.year)]):
        path = output / "bars" / "1m" / f"symbol={ticker}" / f"year={year}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        group.to_parquet(path, index=False)
        paths.append({"path": path.relative_to(output).as_posix(), "sha256": sha256_file(path), "rows": len(group)})
    manifest = {
        "source": "selected_raw_minutes",
        "universe": "fixed_list_only",
        "session": "rth" if rth_only else "full",
        "excluded_outside_rth_duplicates": excluded,
        "identical_rows_removed": identical,
        "symbols": selected,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "split_adjustment_mode": "none",
        "split_events_sha256": sha256_file(split_events_file),
        "inputs": inputs,
        "outputs": paths,
    }
    metadata = output / "manifests" / "selected_minutes.json"
    metadata.parent.mkdir()
    metadata.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
