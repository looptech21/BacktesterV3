import asyncio
import json
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from backtester.analysis.market_data import coverage_csv, history_dates, history_sessions, session_row
from backtester.analysis.minute_audit import regular_minutes
from backtester.config import RunConfig
from backtester.engine import market_check, runner
from backtester.engine.algorithm.QM_MVP import QM_MVP
from backtester.engine.market_check import check_market_data, check_scenarios
from backtester.experiment import experiment_id
from backtester.gui.components.data_quality import affected_sessions
from backtester.gui.services.backtest_service import BacktestService
from backtester.gui.state import init_app_state


def config(root, *, mode="diagnostic", warmup=False, start="2025-06-03", end="2025-06-04"):
    splits = root / "splits.csv"
    splits.write_text("symbol,report_date,split_factor\n")
    return RunConfig.model_validate(
        {
            "data": {
                "parquet_root": root / "bars/1m",
                "cache_root": root / "cache",
                "quality_mode": mode,
                "split_events_file": splits,
                "lean_feed_scope": "full",
            },
            "universe": {"tickers": ["ABC"]},
            "period": {"start_date": start, "end_date": end, "warmup": warmup},
            "output": {"dir": root / "runs"},
        }
    )


def bars(c, *, prior=0):
    start = history_dates(c.period.start_date, prior)[0] if prior else c.period.start_date
    idx = regular_minutes(start, c.period.end_date)
    return pd.DataFrame(
        {"symbol": "ABC", "ts_utc": idx, "open": 5.0, "high": 6.0, "low": 4.0, "close": 5.0, "volume": 100}
    )


def write(c, df):
    path = c.data.parquet_root / "symbol=ABC/year=2025.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def test_dynamic_history_and_legacy_settings(tmp_path):
    c = config(tmp_path)
    assert not c.use_warmup and history_sessions(c) == 103
    assert history_dates(c.period.start_date, 103)[0] == date(2025, 1, 2)
    raw = c.model_dump()
    del raw["period"]["warmup"], raw["data"]["quality_mode"], raw["data"]["halts_file"]
    assert RunConfig.model_validate(raw) == c
    raw["setups"]["common_breakout"]["enabled"] = False
    assert history_sessions(RunConfig.model_validate(raw)) == 63
    raw["setups"]["episodic_pivot"]["atr_period"] = 97
    assert history_sessions(RunConfig.model_validate(raw)) == 98
    raw["setups"]["common_breakout"].update(enabled=True, impulse_lookback_days=100)
    assert history_sessions(RunConfig.model_validate(raw)) == 140
    assert experiment_id(c) != experiment_id(config(tmp_path, warmup=True))


def test_short_session_and_window_alignment():
    d = date(2025, 7, 3)
    row = session_row(d, set(range(570, 780, 5)) - {575}, 5, [])
    assert row["expected_minutes"] == 210 and row["gaps"] == ["09:35-09:40"]
    assert row["opening"] == {"1": None, "5": True, "20": False, "30": False, "60": False}


def test_extended_only_session_is_missing(tmp_path):
    c = config(tmp_path)
    frame = bars(c)
    frame.loc[0, "ts_utc"] = pd.Timestamp("2025-06-03T12:00Z")
    write(c, frame.drop(index=range(1, 390)))
    report = check_market_data(c)
    data = report["symbols"]["ABC"]
    assert data["missing_sessions"] == ["2025-06-03"]
    assert data["days"][0]["premarket_bars"] == 1
    assert data["first_bar_utc"].startswith("2025-06-04")
    assert report["status"] == "warning"
    assert "09:30-16:00" in coverage_csv(report["symbols"])


@pytest.mark.parametrize("defect", ["overlap", "corruption", "horizon", "end", "invalid", "step", "missing", "mode"])
def test_hard_errors_never_dispatch_lean(tmp_path, defect, monkeypatch):
    c = config(tmp_path)
    df = bars(c)
    if defect == "overlap":
        df.loc[1, "ts_utc"] = df.loc[0, "ts_utc"]
        df.loc[1, "high"] = 7
    if defect == "invalid":
        df.loc[1, "low"] = 8
    if defect == "end":
        df = df.iloc[:390]
    path = write(c, df)
    if defect == "corruption":
        path.write_bytes(b"corrupt")
    if defect == "missing":
        path.unlink()
    if defect == "horizon":
        (tmp_path / "manifests").mkdir()
        (tmp_path / "manifests/build_manifest.json").write_text('{"split_horizon_end_date":"2025-06-03"}')
    if defect == "step":
        c = c.model_copy(update={"data": c.data.model_copy(update={"parquet_root": tmp_path / "bars/5m"})})
    if defect == "mode":
        c = c.model_copy(update={"runner": c.runner.model_copy(update={"auto_convert_data": False})})
    monkeypatch.setattr(runner, "run_lean", lambda *a, **kw: pytest.fail("dispatched LEAN"))
    result = runner.run_pipeline(c)
    assert result.status == "error" and len(result.stages) == 1
    assert result.manifest["data_check"]["status"] == "blocked"
    assert not (result.run_dir / "lean_data").exists()
    assert json.loads((result.run_dir / "data_quality.json").read_bytes())["preflight"] == check_market_data(c)


def test_halt_does_not_cover_partial_minutes_or_explain_traded_bars(tmp_path):
    c = config(tmp_path, mode="acceptance")
    path = tmp_path / "halts.csv"
    header = "symbol,halt_date,halt_time,resume_date,resume_trade_time,reason_code\n"
    path.write_text(header + "ABC,2025-06-03,09:30:44,2025-06-03,09:33:19,T1\n")
    c = c.model_copy(update={"data": c.data.model_copy(update={"halts_file": path})})
    df = bars(c, prior=103)
    write(c, df.drop(df.index[[-779, -778]]))
    check = check_market_data(c)
    assert check["status"] == "ready" and check["symbols"]["ABC"]["halt_minutes"] == 2
    write(c, df.drop(df.index[[-780, -779, -778]]))
    assert check_market_data(c)["status"] == "blocked"
    write(c, df)
    assert check_market_data(c)["status"] == "blocked"


def test_history_is_regular_only_and_ignores_future_values(tmp_path):
    c = config(tmp_path, warmup=True)
    df = bars(c, prior=103)
    extra = df.iloc[[-781]].copy()
    extra["ts_utc"] = pd.Timestamp("2025-06-02T21:00Z")
    extra["high"] = extra["close"] = 111
    frame = pd.concat([df, extra], ignore_index=True)
    write(c, frame)
    first = check_market_data(c)
    hist = first["history"]["ABC"]
    assert len(hist) == 103 and hist[-1] == {
        "trading_day": "2025-06-02",
        "open": 5,
        "high": 6,
        "low": 4,
        "close": 5,
        "nominal_close": 5,
        "volume": 39000,
    }
    frame.loc[len(df) - 1, "high"] = 500
    write(c, frame)
    second = check_market_data(c)
    assert second["history"] == first["history"] and first["files"] != second["files"]
    frame.loc[len(df) - 781, "high"] = 7
    write(c, frame)
    assert check_market_data(c)["history"]["ABC"][-1]["high"] == 7


def test_history_seeds_only_last_scan_no_orders(tmp_path):
    algo = QM_MVP.__new__(QM_MVP)
    algo.tickers = ["ABC"]
    algo.run_config = config(tmp_path, warmup=True)
    algo.daily_history = {"ABC": pd.DataFrame(columns=["ticker", "trading_day", "close"])}
    algo.runtime_debug = {}
    algo._scan_daily_history = Mock()
    history = {"ABC": [{"trading_day": "2025-05-30", "close": 4}, {"trading_day": "2025-06-02", "close": 6}]}
    algo._seed_history(history)
    algo._scan_daily_history.assert_called_once_with(
        "ABC", date(2025, 6, 2), algo.daily_history["ABC"], datetime(2025, 6, 2, 20, tzinfo=UTC)
    )
    assert algo.runtime_debug == {"warmup_sessions": {"ABC": 2}}
    with pytest.raises(ValueError, match="warm-up"):
        algo._seed_history({"ABC": [{"trading_day": "2025-06-03", "close": 4}]})


def test_check_grouping_and_changed_input(tmp_path, monkeypatch):
    c = config(tmp_path)
    prices = bars(c)
    write(c, prices)
    other = c.model_copy(update={"execution": c.execution.model_copy(update={"slippage_bps": 8})})
    spy = Mock(wraps=market_check.check_market_data)
    monkeypatch.setattr(market_check, "check_market_data", spy)
    groups = check_scenarios([("a", {}, c), ("b", {}, other)])
    assert spy.call_count == 1 and groups[0][0] == ["a", "b"]
    write(c, prices.iloc[:-390])
    assert check_scenarios([("a", {}, c)])[0][1]["status"] == "blocked"


def test_results_identify_fills_and_remaining_lots(tmp_path):
    c = config(tmp_path)
    write(c, bars(c).iloc[1:])
    check = check_market_data(c)
    result = affected_sessions(
        check,
        {
            "fills": [{"order_id": 4, "symbol": "ABC", "fill_ts_utc": "2025-06-03T15:00:00+00:00"}],
            "open_lots": [{"symbol": "ABC", "entry_fill_ts_utc": "2025-06-03T15:00:00+00:00", "remaining_qty": 15}],
        },
    )
    assert len(result) == 1 and result[0]["Order IDs"] == "4" and result[0]["Still open (qty)"] == 15


def test_real_sweep_gate_persists_block_and_continues(tmp_path, monkeypatch):
    c = config(tmp_path)
    write(c, bars(c))
    strict = config(tmp_path, mode="acceptance")
    calls = []

    def execute(cfg, *args, **kwargs):
        calls.append(cfg.data.quality_mode)
        return runner.StageResult("lean", "skipped", 0, error="test runner"), None

    monkeypatch.setattr(runner, "_stage_lean", execute)
    service = BacktestService(init_app_state(tmp_path / "out"))

    async def sweep():
        job = service.start_sweep([("strict", {}, strict), ("normal", {}, c)], "test")
        await service.get_job(job).task

    asyncio.run(sweep())
    blocked, diagnostic = init_app_state(tmp_path / "out").db.list_runs_by_sweep_group("test")
    assert calls == ["diagnostic"] and diagnostic.status == "skipped"
    assert blocked.status == "error" and "warm-up" in blocked.error
    report = service.load_run_artifacts(Path(blocked.run_dir))["data_quality"]
    assert report["preflight"]["status"] == "blocked"


def test_identical_data_after_check_required_even_if_mtime_preserved(tmp_path, monkeypatch):
    import os

    c = config(tmp_path)
    frame = bars(c)
    path = write(c, frame)
    convert = runner.convert_parquet_to_lean

    def mutate(cfg):
        stat = path.stat()
        frame.loc[0, "high"] = 9
        write(c, frame)
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        return convert(cfg)

    monkeypatch.setattr(runner, "convert_parquet_to_lean", mutate)
    monkeypatch.setattr(runner, "_stage_lean", lambda *a, **kw: pytest.fail("feed changed"))
    result = runner.run_pipeline(c)
    assert result.status == "error" and "Sources changed" in result.error
    assert result.manifest["data_check"]["status"] == "blocked"


def test_disabled_and_enabled_settings_roundtrip_with_old_scenario(tmp_path):
    from backtester.gui.pages.scenario_model import (
        build_effective_config,
        build_empty_single_values,
        default_row_states,
        serialize_row_states,
        validated_scenario,
    )
    from backtester.gui.services.config_service import ConfigService

    service = ConfigService(init_app_state(tmp_path / "out"))
    strict = config(tmp_path, mode="acceptance")
    key = service.save_named_config("strict", strict)
    assert service.load_saved_config(key) == strict
    base = strict.model_dump(mode="json")
    del base["data"]["quality_mode"], base["data"]["halts_file"], base["period"]["warmup"]
    singles = build_empty_single_values(strict)
    for key in ["data.quality_mode", "data.halts_file", "period.warmup"]:
        del singles[key]
    restored = validated_scenario(
        {
            "schema_version": "3.0.0",
            "base_config": base,
            "rows": serialize_row_states(default_row_states(strict)),
            "single_values": singles,
            "name_template": "x_{index}",
        }
    )
    old = build_effective_config(restored["base_config"], restored["row_states"], restored["single_values"])
    assert old.data.quality_mode == "diagnostic" and not old.use_warmup


def test_pilot_minute_comparison_ignores_ambiguous_raw_groups():
    from scripts.audit_market_data import compare_five_minutes

    grid = pd.date_range("2025-03-31 13:30", periods=15, freq="min", tz="UTC")
    raw = pd.DataFrame({"open": 10, "high": 11, "low": 9, "close": 10, "volume": 100}, index=grid)
    conflict = raw.iloc[[0]].assign(high=13)
    prepared = raw.iloc[::5].copy().assign(volume=500)
    prepared.loc[grid[10], "volume"] = 501
    result = compare_five_minutes(pd.concat([raw.drop(grid[6]), conflict]), prepared, grid)
    assert result["excluded_groups"] == 2 and result["common"] == 1
    assert result["different"]["volume"] == 1 and result["mismatch_utc"] == [grid[10].isoformat()]


def test_pilot_conflicts_before_pivot_lookback_do_not_block_it():
    from backtester.analysis.sessions import us_equity_sessions
    from scripts.audit_market_data import pilot_coverage

    info = {
        "days": [
            {"date": str(day), "halt_conflicts": 0, "unresolved_minutes": 0, "halt_minutes": 0}
            for day in us_equity_sessions(date(2025, 1, 2), date(2025, 7, 30))
        ],
        "conflicts": [{"regular": True, "start_ny": "2025-02-28T15:58:00-05:00"}],
        "split_events": [],
    }
    checks = pilot_coverage({"symbols": {"TSLA": info}})
    assert [r["status"] for r in checks] == ["blocked", "candidate", "blocked"]
