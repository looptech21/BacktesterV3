from datetime import date

import pandas as pd
import pytest

from backtester.analysis.market_data import coverage_by_day, history_dates
from backtester.analysis.minute_audit import NY, Halt, audit_symbol, regular_minutes
from backtester.analysis.minute_evidence import minute_evidence
from backtester.analysis.reference_windows import reference_windows
from backtester.analysis.sessions import us_equity_sessions
from scripts.audit_market_data import pilot_coverage


def bars(index):
    return pd.DataFrame({"open": 10.0, "high": 11.0, "low": 9.0, "close": 10.0, "volume": 100.0}, index=index)


def audit(raw, grid, halts=(), other=None):
    report = audit_symbol(raw, grid, halts, other)
    dates = us_equity_sessions(grid[0].date(), grid[-1].date())
    report["days"] = coverage_by_day(raw.tz_convert(NY), dates, 1, halts)
    report["split_events"] = []
    return report


def test_missing_minute_and_conflict_preserve_evidence_without_repair(tmp_path):
    day = date(2025, 5, 30)  # Friday, month ends on Saturday.
    grid = regular_minutes(day, day)
    full = bars(grid)
    raw = pd.concat([full.drop(grid[31]), full.iloc[[0]], full.iloc[[0]].assign(high=12)])
    ref = full.assign(volume=120)
    info = audit(raw, grid, other=ref)
    for tf, times in (("5m", [grid[30]]), ("15m", [grid[0]]), ("1h", [grid[0]])):
        file = tmp_path / "bars" / tf / "symbol=ABC" / "year=2025.parquet"
        file.parent.mkdir(parents=True)
        bars(times).assign(symbol="ABC").reset_index(names="ts_utc").to_parquet(file, index=False)
    inputs = []
    result = minute_evidence("ABC", info, raw, ref, tmp_path, inputs, day)
    assert len(inputs) == 3 and result["conflicts_last_session_of_month"] == 1
    assert len(result["minutes"]) == 31
    conflict, missing = result["minutes"][0], result["minutes"][-1]
    assert [r["high"] for r in conflict["primary"]] == [11, 12]
    assert conflict["reason"] == "conflict" and conflict["reference"]["volume"] == 120
    assert missing["primary"] == [] and missing["reason"] == "reference_trade"
    assert missing["start_ny"].endswith("10:01:00-04:00")
    assert missing["prepared_bar_counts"] == {"5m": 1, "15m": 0, "1h": 1, "1d": None}
    assert grid[31] not in raw.index


def test_halt_reference_contradiction_blocks_window_and_pilot():
    day = date(2025, 7, 3)
    grid = regular_minutes(history_dates(day, 63)[0], day)
    halt = Halt(grid[-2], grid[-1], "T1")
    raw = bars(grid.delete(-2))
    for other, expected in ((None, "candidate"), (bars(grid), "blocked")):
        info = audit(raw, grid, [halt], other)
        result = reference_windows("ABC", info, raw, grid)
        matrix = pilot_coverage({"symbols": {"ABC": info}}, day, day)
        assert [x["status"] for x in matrix] == ["blocked", expected, "blocked"]
        assert result["longest_sessions"] == (64 if other is None else 63)


@pytest.mark.parametrize("defect", ["conflict", "split", "gap", "missing_day"])
def test_lookback_restarts_after_invalid_session(defect):
    day = date(2025, 6, 3)
    grid = regular_minutes(history_dates(day, 63)[0], day)
    raw = bars(grid)
    if defect == "conflict":
        raw = pd.concat([raw, raw.iloc[[0]].assign(low=8)])
    if defect == "gap":
        raw = raw.drop(grid[5])
    info = audit(raw, grid)
    if defect == "split":
        info["split_events"].append({"date": str(grid[0].date())})
    if defect == "missing_day":
        del info["days"][0]
    result = reference_windows("ABC", info, raw, grid)
    assert result["longest_sessions"] == 63
    assert result["windows"][0]["first_evaluation"] == {}
    assert not result["candidates"]
    assert all(r["status"] != "candidate" for r in pilot_coverage({"symbols": {"ABC": info}}, day, day))


def test_reference_windows_pivot_uses_completed_opening_and_prior_history():
    day = date(2025, 6, 3)
    grid = regular_minutes(history_dates(day, 103)[0], day)
    raw = bars(grid)
    opening = grid[-390:-370]
    raw.loc[opening, "open"] = 11
    raw.loc[opening, "volume"] = 5850  # 20 * 5850 == 3 * 390 * 100.
    raw.loc[grid[-1], "volume"] = 1_000_000
    result = reference_windows("ABC", audit(raw, grid), raw, grid)
    assert result["windows"][0]["first_evaluation"]["breakout"] == str(day)
    assert result["required_sessions"] == {"breakout": 103, "pivot": 63}
    (pivot,) = result["candidates"]
    assert pivot["trade_day"] == str(day) and pivot["opening_volume_ratio"] == 3
    assert pivot["data_start"] == "2025-03-04"
    raw.loc[opening[-1], "volume"] -= 1
    below = reference_windows("ABC", audit(raw, grid), raw, grid)
    assert not below["candidates"] and len(below["pivot_gap_days"]) == 1
    alternate = reference_windows("ABC", audit(raw, grid), raw, grid, "wp9")
    (candidate,) = alternate["candidates"]
    assert candidate["volume_available_minute"] == 7
    # A legitimate halt explains a missing minute, but cannot supply opening volume.
    missing = raw.drop(opening[5])
    halt = Halt(opening[5], opening[6], "T1")
    interrupted = reference_windows("ABC", audit(missing, grid, [halt]), missing, grid)
    assert interrupted["pivot_gap_days"][0]["opening_volume_ratio"] is None
    assert not interrupted["candidates"]


def test_pivot_control_changes_only_named_parameters_and_keeps_hard_cap(tmp_path):
    from scripts.validate_warmup import pilot_config

    args = (tmp_path, "UBER", "pivot", "acceptance", None, date(2022, 8, 2), date(2022, 8, 22), "wp9")
    base = pilot_config(*args)
    cap = pilot_config(*args, pivot_stop_multiple=1.5)
    shorter = pilot_config(*args, pivot_stop_multiple=1.5, pivot_trailing_days=10)
    assert len({c.run_name for c in (base, cap, shorter)}) == 3
    expected = base.model_dump(exclude={"run_name"})
    pivot = expected["setups"]["episodic_pivot"]
    assert pivot["max_stop_multiple"] == 1 and pivot["trailing_ma_days"] == 20
    assert pivot["min_opening_volume_ratio"] == 1 and pivot["stop_cap_mode"] == "hard"
    pivot["max_stop_multiple"] = 1.5
    assert cap.model_dump(exclude={"run_name"}) == expected
    pivot["trailing_ma_days"] = 10
    assert shorter.model_dump(exclude={"run_name"}) == expected
    with pytest.raises(ValueError, match="max_stop_multiple_hard"):
        pilot_config(*args, pivot_stop_multiple=1.51)
    with pytest.raises(ValueError, match="enabled pivot"):
        pilot_config(tmp_path, "TEST", "breakout", "acceptance", None, pivot_stop_multiple=1.5)


def test_comparison_extract_is_separate_complete_and_diagnostic(tmp_path, monkeypatch):
    from scripts import validate_warmup

    monkeypatch.setattr(validate_warmup, "OUTPUT", tmp_path)
    monkeypatch.setattr(validate_warmup, "load_split_events", lambda *args, **kwargs: {})
    source = tmp_path / "test.parquet"
    day = date(2025, 1, 15)
    history = history_dates(day, 63)
    grid = regular_minutes(history[0], day)
    data = bars(grid).assign(symbol="TEST").reset_index(names="ts")
    feed = tmp_path / "isolated"
    cfg = validate_warmup.pilot_config(feed, "TEST", "pivot", "diagnostic", None, day, day, "wp9")
    data.iloc[1:].to_parquet(source)
    with pytest.raises(ValueError, match="missing"):
        validate_warmup.prepare_reference(source, cfg)
    strict = validate_warmup.pilot_config(feed, "TEST", "pivot", "acceptance", None, day, day)
    with pytest.raises(ValueError, match="diagnostic"):
        validate_warmup.prepare_reference(source, strict)
    assert not feed.exists()
    data.to_parquet(source)
    validate_warmup.prepare_reference(source, cfg)
    files = sorted(cfg.data.parquet_root.glob("symbol=TEST/*.parquet"))
    assert len(files) == 2 and sum(len(pd.read_parquet(p)) for p in files) == len(grid)
    assert (feed / "reference.json").exists()
    with pytest.raises(FileExistsError):
        validate_warmup.prepare_reference(source, cfg)


def test_case_search_checks_unique_minutes_before_gap_and_early_volume(tmp_path):
    from scripts.find_pivot_cases import find_cases

    periods = pd.period_range("2025-03", "2025-06", freq="M")
    grid = regular_minutes(date(2025, 3, 1), date(2025, 6, 30))
    df = bars(grid).reset_index(names="timestamp").assign(ticker="VALID")
    df.loc[:, "close"] = 5.2
    df.loc[:, "low"] = 5.0
    df.loc[grid[-390] == df.timestamp, "open"] = 5.72
    df.loc[df.timestamp.isin(grid[-390:-370]), "volume"] = 1950
    # Another ticker has the same row count but both a missing and a conflicting minute.
    wrong = df[df.timestamp != grid[-392]].copy()
    wrong = pd.concat([wrong, wrong.iloc[[-1 - 390]].assign(close=5.1)]).assign(ticker="WRONG")
    late = df.copy().assign(ticker="LATE")
    late.loc[late.timestamp == grid[-371], "volume"] = 1949
    late.loc[late.timestamp == grid[-370], "volume"] = 100_000
    full = pd.concat([df, wrong, late])
    files = {}
    for period in periods:
        path = tmp_path / f"ohlcv_{period}.parquet"
        full.loc[full.timestamp.dt.month == period.month].to_parquet(path, index=False, row_group_size=6000)
        files[period] = path
    result = find_cases(files)
    (item,) = result["candidates"]
    assert item["symbol"] == "VALID" and item["gap_pct"] == 10 and item["volume_ratio"] == 1
    assert item["trade_day"] == date(2025, 6, 30)
    assert item["start"] == history_dates(item["trade_day"], 63)[0]
    assert len(result["inputs"]) == 4
