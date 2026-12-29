import json
import zipfile
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from backtester.engine import data_converter as converter


def _config(tmp_path: Path, resolution: str = "5m", day: date = date(2025, 7, 15)) -> converter.ConversionConfig:
    return converter.ConversionConfig(
        parquet_root=tmp_path / "bars" / resolution,
        lean_data_root=tmp_path / "run",
        cache_root=tmp_path / "cache",
        tickers=["QBTS"],
        start_date=day,
        end_date=day,
        timezone="America/New_York",
        rth_start="09:30",
        rth_end="16:00",
    )


def _source(cfg: converter.ConversionConfig, *times: datetime, high: float = 16.15) -> Path:
    path = cfg.parquet_root / "symbol=QBTS/year=2025.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {
            "symbol": "QBTS",
            "ts_utc": times,
            "open": 15.91,
            "high": high,
            "low": 15.81,
            "close": 15.95,
            "volume": 100,
            "is_rth": True,
        }
    ).to_parquet(path, index=False)
    return path


def _zip(cfg: converter.ConversionConfig) -> Path:
    return cfg.lean_data_root / f"equity/usa/minute/qbts/{cfg.start_date:%Y%m%d}_trade.zip"


@pytest.mark.parametrize(("month", "utc_hour"), [(1, 14), (7, 13)])
@pytest.mark.parametrize(("name", "minutes"), [("1m", 1), ("5m", 5), ("15m", 15), ("1h", 60)])
def test_completed_intervals_only(tmp_path: Path, month: int, utc_hour: int, name: str, minutes: int) -> None:
    first = datetime(2025, month, 15, utc_hour, 30, tzinfo=UTC)
    cfg = _config(tmp_path, name, first.date())
    duration = timedelta(minutes=minutes)
    _source(cfg, first, first + duration)
    report = converter.convert_parquet_to_lean(cfg)
    with zipfile.ZipFile(_zip(cfg)) as archive:
        data = archive.read(archive.namelist()[0])
    assert [int(row.split(b",")[0]) // 60_000 + 1 for row in data.splitlines()] == [
        570 + minutes,
        570 + 2 * minutes,
    ]
    assert report.quality["last_real_bar_utc"]["QBTS"] == (first + 2 * duration).isoformat()
    assert report.quality["symbols"]["QBTS"]["session_dates"] == [first.date().isoformat()]
    assert not report.quality["errors"]
    assert len(report.quality["inputs"][0]["sha256"]) == 64
    for i in range(2 * minutes + 2):
        assert converter.is_real_bar_end(cfg.lean_data_root, "QBTS", first + timedelta(minutes=i)) == (
            i in {minutes, 2 * minutes}
        )


def test_cache_is_checked_and_only_requested_days_reach_each_run(tmp_path: Path) -> None:
    first = datetime(2025, 7, 15, 13, 30, tzinfo=UTC)
    cfg = replace(_config(tmp_path), end_date=date(2025, 7, 16))
    _source(cfg, first, first + timedelta(days=1))
    converter.convert_parquet_to_lean(cfg)
    replay = replace(cfg, lean_data_root=tmp_path / "replay")
    assert converter.convert_parquet_to_lean(replay).skipped_files == 2
    original = _zip(cfg).read_bytes()
    for path in cfg.cache_root.rglob("*.zip"):
        path.write_bytes(b"corrupt")
    repaired = replace(cfg, lean_data_root=tmp_path / "repaired")
    result = converter.convert_parquet_to_lean(repaired)
    assert result.converted_files == 2
    assert result.quality["corrupt_cached_zips"] == 2
    assert _zip(cfg).read_bytes() == original
    _source(cfg, first)
    shorter = replace(cfg, lean_data_root=tmp_path / "shorter")
    report = converter.convert_parquet_to_lean(shorter)
    assert len(list(shorter.lean_data_root.rglob("*.zip"))) == 1
    assert any("last real" in error for error in report.quality["errors"])
    assert len(list(cfg.lean_data_root.rglob("*.zip"))) == 2


def test_report_missing_corrupt_and_manifest_horizon(tmp_path: Path) -> None:
    cfg = replace(_config(tmp_path), tickers=["QBTS", "MSFT", "FFAI"])
    _source(cfg, datetime(2025, 7, 15, 13, 30, tzinfo=UTC))
    bad = cfg.parquet_root / "symbol=MSFT" / "year=2025.parquet"
    bad.parent.mkdir()
    bad.write_bytes(b"bad input")
    manifest = tmp_path / "manifests/build_manifest.json"
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({"split_horizon_end_date": "2025-07-14"}))
    with pytest.raises(ValueError, match="horizon"):
        converter.convert_parquet_to_lean(cfg)
    manifest.unlink()
    quality = converter.convert_parquet_to_lean(cfg).quality
    errors = " ".join(quality["errors"])
    assert "MSFT" in errors and "FFAI" in errors
    assert quality["symbols"]["FFAI"]["missing_years"] == [2025]
    assert "QBTS" in quality["last_real_bar_utc"] and "MSFT" not in quality["last_real_bar_utc"]


def test_overlapping_intervals_rejected(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    first = datetime(2025, 7, 15, 13, 30, tzinfo=UTC)
    _source(cfg, first, first + timedelta(minutes=1))
    with pytest.raises(RuntimeError, match="overlap"):
        converter.convert_parquet_to_lean(cfg)


def test_hour_straddling_regular_close_excluded_from_regular_session(tmp_path: Path) -> None:
    cfg = replace(_config(tmp_path, "1h"), lean_feed_scope="rth")
    first = datetime(2025, 7, 15, 18, 30, tzinfo=UTC)
    _source(cfg, first, first + timedelta(hours=1))
    report = converter.convert_parquet_to_lean(cfg)
    assert report.rows_written == 1
    assert report.quality["symbols"]["QBTS"]["mixed_session_bars"] == 1
    assert report.quality["last_real_bar_utc"]["QBTS"] == "2025-07-15T19:30:00+00:00"


def test_later_interval_change_leaves_earlier_available_rows_identical(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    first = datetime(2025, 7, 15, 13, 30, tzinfo=UTC)
    path = _source(cfg, first, first + timedelta(minutes=5))
    before = converter.convert_parquet_to_lean(cfg)
    later = pd.read_parquet(path)
    later.loc[1, "high"] = 99.0
    later.to_parquet(path, index=False)
    replay = replace(cfg, lean_data_root=tmp_path / "replay")
    after = converter.convert_parquet_to_lean(replay)
    assert before.quality["inputs"][0]["sha256"] != after.quality["inputs"][0]["sha256"]
    with zipfile.ZipFile(_zip(cfg)) as original, zipfile.ZipFile(_zip(replay)) as updated:
        member = original.namelist()[0]
        previous, current = original.read(member).splitlines(), updated.read(member).splitlines()
    assert previous[0] == current[0] and previous[1] != current[1]


def test_corrupt_run_zip_with_intact_sidecar_is_never_reused(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    _source(cfg, datetime(2025, 7, 15, 13, 30, tzinfo=UTC))
    converter.convert_parquet_to_lean(cfg)
    path = _zip(cfg)
    assert Path(f"{path}.meta.json").is_file()
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("20250715_qbts_minute_trade.csv", b"34000000,0,0,0,0,0\n")
    with pytest.raises(ValueError, match="corrupt"):
        converter.convert_parquet_to_lean(cfg)


def test_removing_symbol_does_not_expose_previous_zip(tmp_path: Path) -> None:
    cfg = replace(_config(tmp_path), tickers=["QBTS", "AAPL"])
    first = datetime(2025, 7, 15, 13, 30, tzinfo=UTC)
    path = _source(cfg, first)
    other = cfg.parquet_root / "symbol=AAPL/year=2025.parquet"
    other.parent.mkdir()
    pd.read_parquet(path).assign(symbol="AAPL").to_parquet(other)
    converter.convert_parquet_to_lean(cfg)
    before = cfg.lean_data_root / "equity/usa/minute/aapl/20250715_trade.zip"
    assert before.is_file()
    other.rename(other.with_suffix(".absent"))
    replay = replace(cfg, lean_data_root=tmp_path / "replay")
    result = converter.convert_parquet_to_lean(replay)
    assert result.quality["symbols"]["AAPL"]["missing_years"] == [2025]
    assert not (replay.lean_data_root / before.relative_to(cfg.lean_data_root)).exists()
    assert before.is_file()


def test_empty_selected_source_manifest_is_not_a_provenance_proof(tmp_path: Path) -> None:
    cfg = _config(tmp_path, "1m")
    _source(cfg, datetime(2025, 7, 15, 13, 30, tzinfo=UTC))
    path = tmp_path / "manifests/selected_minutes.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"start_date": "2025-07-15", "end_date": "2025-07-15", "outputs": []}))
    report = converter.convert_parquet_to_lean(cfg)
    assert any("provenance" in error for error in report.quality["errors"])


def test_consecutive_bars_still_missing_regular_open_and_close(tmp_path):
    cfg = _config(tmp_path, "1m")
    t = datetime(2025, 7, 15, 13, 34, tzinfo=UTC)
    _source(cfg, t, t + timedelta(minutes=1))
    quality = converter.convert_parquet_to_lean(cfg).quality
    assert quality["warnings"]
    assert quality["symbols"]["QBTS"]["incomplete_regular_sessions"] == ["2025-07-15"]
    assert quality["symbols"]["QBTS"]["missing_regular_minutes"] == 388


def test_missing_minutes_cover_half_day_and_whole_session_but_not_holiday(tmp_path):
    cfg = replace(_config(tmp_path, "1m", date(2025, 7, 2)), end_date=date(2025, 7, 7))
    _source(
        cfg,
        datetime(2025, 7, 3, 13, 30, tzinfo=UTC),
        datetime(2025, 7, 3, 16, 59, tzinfo=UTC),
        datetime(2025, 7, 7, 13, 30, tzinfo=UTC),
    )
    stats = converter.convert_parquet_to_lean(cfg).quality["symbols"]["QBTS"]
    assert stats["missing_regular_minutes_by_day"] == {"2025-07-02": 390, "2025-07-03": 208, "2025-07-07": 389}
    assert stats["missing_regular_minutes"] == 987
    assert stats["regular_hours_gaps"] == 1
