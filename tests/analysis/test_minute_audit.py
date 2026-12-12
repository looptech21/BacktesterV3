from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from backtester.analysis.minute_audit import (
    MINUTE,
    NY,
    Halt,
    audit_symbol,
    exposed_minutes,
    indexed_bars,
    paired_reference,
    read_halts,
    read_reference,
    regular_minutes,
)


def _frame(times: pd.DatetimeIndex, price: float = 10) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "symbol": "QBTS",
            "ts_utc": times,
            "open": price,
            "high": price + 1,
            "low": price - 1,
            "close": price,
            "volume": 250,
        }
    )


def _bars(times: pd.DatetimeIndex, price: float = 10) -> pd.DataFrame:
    return indexed_bars(_frame(times, price), "QBTS")


def test_grid_skips_holidays_and_tracks_clock_change_and_early_close():
    grid = regular_minutes(date(2025, 3, 7), date(2025, 3, 10))
    assert len(grid) == 780
    assert grid[0] == pd.Timestamp("2025-03-07T14:30Z")
    assert grid[390] == pd.Timestamp("2025-03-10T13:30Z")
    half = regular_minutes(date(2025, 7, 3), date(2025, 7, 6))
    assert len(half) == 210
    assert half[-1] == pd.Timestamp("2025-07-03T16:59Z")
    with pytest.raises(ValueError, match="No regular"):
        regular_minutes(date(2025, 7, 4), date(2025, 7, 6))


def test_conflicts_never_fill_another_minute_or_mutate_the_input():
    grid = regular_minutes(date(2025, 7, 3), date(2025, 7, 3))
    after_close = grid[-1:] + MINUTE
    raw = pd.concat([_bars(grid[:1]), _bars(grid[:1]), _bars(grid[:1], 12), _bars(after_close), _bars(after_close, 12)])
    original = raw.copy()
    report = audit_symbol(raw, grid, [], _bars(grid, 12))
    pd.testing.assert_frame_equal(raw, original)
    assert report["identical_rows_removed"] == 1
    assert report["conflicting_rth"] == report["conflicting_outside_rth"] == 1
    assert report["observed"] == 1 and report["missing"] == 209
    assert report["conflicts"][0]["exact_matches"] == 1
    assert len(report["conflicts"][0]["candidates"]) == 2
    assert report["comparison"]["common_unambiguous"] == 0
    assert report["conflicts"][1]["reference"] is None
    assert report["intervals"][0]["end_exclusive_ny"] == "2025-07-03T13:00:00-04:00"
    with pytest.raises(ValueError, match="unique"):
        paired_reference(raw, _bars(grid), grid, [])


def test_empty_symbol_and_missing_whole_day_do_not_bridge_sessions():
    grid = regular_minutes(date(2025, 3, 7), date(2025, 3, 10))
    report = audit_symbol(_bars(grid[:0]), grid, [])
    assert report["missing_by_reason"] == {"unresolved": 780}
    assert [i["minutes"] for i in report["intervals"]] == [390, 390]
    assert audit_symbol(_bars(grid), grid, [])["intervals"] == []


def test_only_whole_minutes_until_trading_resumes_are_explained(tmp_path: Path):
    archive = tmp_path / "halts.csv"
    archive.write_text(
        "symbol,halt_date,halt_time,resume_date,resume_quote_time,resume_trade_time,reason_code\n"
        "QBTS,2025-03-12,10:35:44,2025-03-12,11:45:00,11:50:14,T1\n"
        "QBTS,2025-03-12,09:45:00,2025-03-12,09:50:00,,T1\n"
        "QBTS.WS,2025-03-12,09:30:00,2025-03-12,,16:00:00,T1\n"
    )
    halts = read_halts(archive, ["QBTS"])["QBTS"]
    assert len(halts) == 1
    grid = regular_minutes(date(2025, 3, 12), date(2025, 3, 12))
    raw = _bars(grid.delete(slice(65, 141)))
    report = audit_symbol(raw, grid, halts)
    assert report["missing_by_reason"] == {"halt": 74, "unresolved": 2}
    assert [r["minutes"] for r in report["intervals"]] == [1, 74, 1]
    assert report["intervals"][1]["start_ny"] == "2025-03-12T10:36:00-04:00"
    assert report["intervals"][1]["end_exclusive_ny"] == "2025-03-12T11:50:00-04:00"


def test_paired_test_changes_only_reference_coverage_and_excludes_halts():
    grid = regular_minutes(date(2025, 7, 3), date(2025, 7, 3))
    halts = [Halt(grid[2].tz_convert(NY), grid[4].tz_convert(NY), "T1")]
    raw = _bars(grid.delete([0, 2, 3, 11]))
    reference = _bars(grid.delete([2, 3]), 17)
    report = audit_symbol(raw, grid, halts, reference)
    assert report["missing_by_reason"] == {"halt": 2, "reference_trade": 2}
    assert report["comparison"]["volume_in_raw_gaps"] == 500
    assert report["comparison"]["same_ohlcv"] == 0
    full, masked = paired_reference(raw, reference, grid, halts)
    pd.testing.assert_frame_equal(full, reference, check_freq=False)
    pd.testing.assert_frame_equal(masked, reference.loc[raw.index], check_freq=False)
    assert full.index.difference(masked.index).tolist() == [grid[0], grid[11]]
    assert masked.open.eq(17).all() and raw.open.eq(10).all()


def test_halt_contradiction_missing_comparator_or_zero_volume_block_pair():
    grid = regular_minutes(date(2025, 7, 3), date(2025, 7, 3))
    raw = _bars(grid[1:])
    ref = _bars(grid)
    halts = [Halt(grid[0], grid[1], "T1")]
    assert audit_symbol(raw, grid, halts, ref)["missing_by_reason"] == {"contradiction": 1}
    for other, events in [(ref, halts), (ref.iloc[:-1], []), (ref.assign(volume=0), []), (raw, [])]:
        with pytest.raises(ValueError, match="Unresolved"):
            paired_reference(raw, other, grid, events)


def test_bad_reference_cannot_be_used_as_evidence(tmp_path: Path):
    day = date(2025, 7, 3)
    grid = regular_minutes(day, day)
    path = tmp_path / "QBTS.parquet"
    data = _frame(grid).rename(columns={"ts_utc": "ts"})
    for frame in [
        pd.concat([data, data]),
        data.assign(symbol="QBTS.WS"),
        data.assign(low=14),
        data.assign(ts=grid.tz_localize(None)),
        data.assign(ts=grid + pd.Timedelta(seconds=1)),
    ]:
        frame.to_parquet(path, index=False)
        with pytest.raises(ValueError):
            read_reference(path, "QBTS", day, day)


def test_exposure_uses_signed_fills_up_to_start_not_the_missing_bar_end():
    times = regular_minutes(date(2025, 7, 3), date(2025, 7, 3))[:4]
    fills = [
        {"symbol": s, "fill_quantity": qty, "fill_ts_utc": times[i].isoformat()}
        for s, qty, i in [("AAPL", 30, 0), ("QBTS", -20, 3), ("QBTS", 30, 1), ("QBTS", -10, 2)]
    ]
    assert exposed_minutes(fills, times, "QBTS") == [times[1].isoformat(), times[2].isoformat()]


def test_opening_windows_use_strict_cross_and_exclude_incomplete_days():
    grid = regular_minutes(date(2025, 7, 2), date(2025, 7, 3))
    raw = _bars(grid[:-1])
    reference = _bars(grid)
    # First high is 11 for both. A tie at 09:31 never counts, 11.01 at 09:32 counts once.
    raw.loc[grid[2], "high"] = 11.01
    raw.loc[grid[392], "high"] = 12
    windows = audit_symbol(raw, grid, [], reference)["comparison"]["opening_highs"]
    assert windows["complete_sessions"] == 1
    assert windows["windows"]["1"] == {"different_high": 0, "different_first_cross": 1, "one_sided_cross": 1}
    for n in ["5", "60"]:
        assert windows["windows"][n] == {"different_high": 1, "different_first_cross": 0, "one_sided_cross": 0}
