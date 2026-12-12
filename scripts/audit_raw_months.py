"""Read the raw ticker column and timestamp metadata. Never infer security identity from a ticker."""

import json
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

from backtester.engine.split_adjustments import load_split_events
from backtester.paths import DATA_ROOT, SPLIT_EVENTS_FILE


def inspect_month(path: Path) -> tuple[set[str], dict]:
    with pq.ParquetFile(path, read_dictionary=["ticker"]) as file:
        tickers = set()
        missing = 0
        for batch in file.iter_batches(columns=["ticker"], batch_size=1048576):
            col = batch.column(0)
            missing += col.null_count
            tickers.update(pc.unique(col).to_pylist())
        tickers.discard(None)
        idx = file.schema_arrow.get_field_index("timestamp")
        bounds = [file.metadata.row_group(i).column(idx).statistics for i in range(file.metadata.num_row_groups)]
        if not all(b and b.has_min_max for b in bounds):
            raise ValueError(f"Incomplete time metadata: {path}")
        zone = ZoneInfo("America/New_York")
        return tickers, {
            "source": path.name,
            "bytes": path.stat().st_size,
            "rows": file.metadata.num_rows,
            "min_et": min(b.min for b in bounds).astimezone(zone).isoformat(),
            "max_et": max(b.max for b in bounds).astimezone(zone).isoformat(),
            "missing_ticker": missing,
            "tickers": len(tickers),
            "columns": file.schema_arrow.names,
        }


def main() -> None:
    root = DATA_ROOT / "OHLCV-1m_from_2015" / "data"
    months = []
    previous, seen, reappearing = set(), set(), set()
    for month in pd.period_range("2015-01", "2025-07", freq="M"):
        current, info = inspect_month(root / f"ohlcv_{month}.parquet")
        returned = (current - previous) & seen
        info.update(new=len(current - seen), absent=len(previous - current), returned=len(returned))
        reappearing.update(returned)
        months.append(info)
        previous = current
        seen.update(current)
        if len(months) % 12 == 0:
            print(month, info["tickers"], flush=True)
    actions = load_split_events(SPLIT_EVENTS_FILE, tickers=seen, end_date=date(2025, 7, 31))
    counts = {
        "months": len(months),
        "rows": sum(m["rows"] for m in months),
        "bytes": sum(m["bytes"] for m in months),
        "distinct_tickers": len(seen),
        "absent_in_last_month": len(seen - previous),
        "reappeared_after_missing_month": len(reappearing),
        "splits_in_period": sum(event.ex_date >= date(2015, 1, 1) for events in actions.values() for event in events),
        "null_tickers": sum(m["missing_ticker"] for m in months),
    }
    output = Path("outputs/validation/raw_months.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"counts": counts, "months": months}, indent=2), encoding="utf8")
    print(counts)


if __name__ == "__main__":
    main()
