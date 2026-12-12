from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from backtester.engine.selected_minutes import prepare_selected_minutes


def _month(folder: Path, month: int, *, price: float = 10) -> None:
    folder = folder / "raw"
    folder.mkdir(exist_ok=True)
    timestamp = pd.Timestamp(2025, month, 12, 13, 30, tz="UTC")
    pd.DataFrame(
        {
            "timestamp": [timestamp, timestamp, timestamp + pd.Timedelta(minutes=1)],
            "ticker": ["QBTS", "OTHER", "AAPL"],
            "open": price,
            "high": price,
            "low": price,
            "close": price,
            "volume": 100,
        }
    ).to_parquet(folder / f"ohlcv_2025-{month:02d}.parquet", index=False)


def _prepare(folder: Path, output: Path) -> dict:
    return prepare_selected_minutes(
        symbols=["QBTS", "AAPL"],
        start=date(2025, 3, 1),
        end=date(2025, 7, 31),
        raw_root=folder / "raw",
        split_events_file=folder / "splits.csv",
        output=output,
    )


def test_fixed_symbols_and_past_prices_independent_of_later_month(tmp_path: Path) -> None:
    (tmp_path / "splits.csv").write_text("symbol,report_date,split_factor\nAAPL,2020-08-31,4:1\n")
    for month in range(3, 8):
        _month(tmp_path, month)
    report = _prepare(tmp_path, tmp_path / "before")
    _month(tmp_path, 7, price=1000)
    after = _prepare(tmp_path, tmp_path / "after")
    assert report["symbols"] == after["symbols"] == ["AAPL", "QBTS"]
    assert len(report["inputs"]) == 5
    assert report["inputs"][-1]["sha256"] != after["inputs"][-1]["sha256"]
    for ticker in report["symbols"]:
        path = f"bars/1m/symbol={ticker}/year=2025.parquet"
        original = pd.read_parquet(tmp_path / "before" / path)
        changed = pd.read_parquet(tmp_path / "after" / path)
        assert original["symbol"].tolist() == [ticker] * 5
        pd.testing.assert_frame_equal(original.iloc[:-1], changed.iloc[:-1])
        assert changed.iloc[-1]["close"] == 1000
    with pytest.raises(FileExistsError):
        _prepare(tmp_path, tmp_path / "before")


def test_missing_month_or_split_cannot_produce_a_valid_subset(tmp_path: Path) -> None:
    splits = tmp_path / "splits.csv"
    splits.write_text("symbol,report_date,split_factor\nAAPL,2025-04-01,4:1\n")
    with pytest.raises(ValueError, match="split.*AAPL"):
        _prepare(tmp_path, tmp_path / "split")
    splits.write_text("symbol,report_date,split_factor\n")
    with pytest.raises(FileNotFoundError, match="2025-03"):
        _prepare(tmp_path, tmp_path / "missing")
    assert not (tmp_path / "missing").exists()


def test_identical_rows_collapsed_conflicts_rejected_and_outside_rth_disclosed(tmp_path: Path) -> None:
    splits = tmp_path / "splits.csv"
    splits.write_text("symbol,report_date,split_factor\n")
    _month(tmp_path, 7)
    raw = tmp_path / "raw/ohlcv_2025-07.parquet"
    data = pd.read_parquet(raw)
    data["timestamp"] = pd.Timestamp("2025-07-03T16:59:00Z")
    late = data.assign(timestamp=pd.Timestamp("2025-07-03T17:00:00Z"))
    pd.concat([data, data, late, late.assign(high=11)], ignore_index=True).to_parquet(raw)
    args = {
        "symbols": ["QBTS"],
        "start": date(2025, 7, 3),
        "end": date(2025, 7, 3),
        "raw_root": raw.parent,
        "split_events_file": splits,
        "output": tmp_path / "selected",
    }
    with pytest.raises(ValueError, match="Conflicting.*QBTS"):
        prepare_selected_minutes(**args)
    result = prepare_selected_minutes(**args, rth_only=True)
    assert result["identical_rows_removed"] == 1
    assert result["outputs"][0]["rows"] == 1
    assert result["excluded_outside_rth_duplicates"] == [
        {
            "symbol": "QBTS",
            "timestamp": "2025-07-03T17:00:00+00:00",
            "rows": 2,
            "conflicting": True,
        }
    ]
