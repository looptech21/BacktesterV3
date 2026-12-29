import hashlib
import json
import sys
import zipfile
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from backtester.analysis.market_data import session_row
from backtester.config import ExecutionConfig, RunConfig
from backtester.engine.algorithm.execution import install_cost_models
from backtester.engine.algorithm.QM_MVP import QM_MVP
from backtester.engine.data_converter import convert_parquet_to_lean
from backtester.engine.historical import listing_at, read_listings
from backtester.engine.market_check import check_market_data, conversion_config
from backtester.paths import FROZEN_DATASET_ROOT


def frozen_case(root, factor):
    base = root / FROZEN_DATASET_ROOT.name
    data = base / "bars/5m"
    archive = root / "splits.csv"
    archive.write_text(
        "symbol,report_date,split_factor\n"
        + ("NVDA,2021-07-20,4:1\nNVDA,2024-06-10,10:1\n" if factor == 40 else "")
        + "NVDA,2026-01-02,2:1\n"
    )
    (base / "manifests").mkdir(parents=True)
    (base / "manifests/build_manifest.json").write_text(
        json.dumps(
            {
                "split_horizon_end_date": "2025-07-31",
                "split_events_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            }
        )
    )
    folder = data / "symbol=NVDA"
    folder.mkdir(parents=True)
    timestamps = pd.date_range("2018-10-24 13:30", periods=78, freq="5min", tz="UTC")
    price = 199.32 / factor
    pd.DataFrame(
        {
            "symbol": "NVDA",
            "ts_utc": timestamps,
            "open": price,
            "close": price,
            "high": price,
            "low": price,
            "volume": 100 * factor,
        }
    ).to_parquet(folder / "year=2018.parquet")
    return RunConfig.model_validate(
        {
            "data": {
                "parquet_root": data,
                "lean_data_root": root / "lean",
                "cache_root": root / "cache",
                "split_events_file": archive,
            },
            "period": {"start_date": "2018-10-24", "end_date": "2018-10-24"},
            "universe": {"tickers": ["NVDA"]},
            "setups": {"common_breakout": {"entry_ladder_minutes": [5]}, "episodic_pivot": {"enabled": False}},
        }
    )


def test_later_split_does_not_change_feed_or_turnover(tmp_path):
    feeds = []
    for factor in (1, 40):
        root = tmp_path / str(factor)
        root.mkdir()
        cfg = frozen_case(root, factor)
        report = check_market_data(cfg)
        assert not report["errors"]
        assert report["price_units"]["price_scale"] == {"NVDA": factor}
        actual = convert_parquet_to_lean(conversion_config(cfg, ["NVDA"]))
        assert actual.quality["price_units"] == report["price_units"]
        assert actual.rows_adjusted == 0
        with zipfile.ZipFile(next((root / "lean").rglob("*.zip"))) as archive:
            feeds.append(archive.read(archive.namelist()[0]))
        cfg.data.split_events_file.write_text("symbol,report_date,split_factor\n")
        assert check_market_data(cfg)["status"] == "blocked"
        with pytest.raises(ValueError, match="verified split archive"):
            convert_parquet_to_lean(conversion_config(cfg, ["NVDA"]))
    assert feeds[0] == feeds[1]
    assert feeds[0].splitlines()[0].split(b",")[1:] == [b"1993200"] * 4 + [b"100"]


def test_nominal_filter_and_fee_across_splits(monkeypatch):
    a = QM_MVP()
    a.unit_changes = {"NVDA": [{"date": "2021-07-20", "factor": 4}, {"date": "2024-06-10", "factor": 10}]}
    a._universe_filter_settings = lambda: {"min_price": 5}
    hist = pd.DataFrame({"trading_day": [date(2018, 10, 24)]})
    passed, _, proof = a._evaluate_universe_filters(
        ticker="NVDA", day=date(2018, 10, 24), signal_day=date(2018, 10, 25), hist=hist, close_value=4.983
    )
    assert passed and proof["close"] == 199.32
    assert a._share_units("NVDA", date(2021, 7, 20)) == 10
    assert a._share_units("NVDA", date(2024, 6, 10)) == 1
    monkeypatch.setitem(
        sys.modules,
        "AlgorithmImports",
        SimpleNamespace(CashAmount=lambda amount, ccy: amount, OrderFee=lambda x: x, FeeModel=object),
    )
    fees = []
    security = SimpleNamespace(SetFeeModel=fees.append, SetSlippageModel=lambda _: None)
    today = date(2018, 10, 24)
    install_cost_models(security, ExecutionConfig(), {}, lambda: a._share_units("NVDA", today))
    order = SimpleNamespace(Order=SimpleNamespace(Quantity=4000))
    assert fees[0].GetOrderFee(order) == 1
    today = date(2024, 6, 10)
    assert fees[0].GetOrderFee(order) == 20


def test_listing_only_after_effective_and_known(tmp_path):
    path = tmp_path / "venues.csv"
    path.write_text(
        "symbol,effective_date,known_at_utc,status\n"
        "ABC,2024-01-01,2024-01-02T15:00:00Z,listed\n"
        "ABC,2024-04-01,2024-04-01T20:01:00Z,otc\n"
        "ABC,2024-04-04,2024-03-31T12:00:00Z,delisted\n"
    )
    a = QM_MVP()
    a.listing_history = read_listings(path, ["ABC"])
    a._universe_filter_settings = lambda: {"exclude_otc": True}
    assert listing_at(a.listing_history["ABC"], date(2024, 1, 1), datetime(2024, 1, 1, 21, tzinfo=UTC)) is None
    for day, reason in [(1, None), (2, "UNIVERSE_OTC"), (3, "UNIVERSE_DELISTED"), (4, "UNIVERSE_DELISTED")]:
        ok, code, _ = a._evaluate_universe_filters(
            ticker="ABC", day=date(2024, 4, day), signal_day=date(2024, 4, day + 1), hist=pd.DataFrame(), close_value=10
        )
        assert ok is (reason is None) and code == reason


def test_listing_history_requires_publication_by_early_close(tmp_path):
    cfg = frozen_case(tmp_path, 1)
    path = tmp_path / "listings.csv"
    cfg = cfg.model_copy(update={"data": cfg.data.model_copy(update={"listing_history_file": path})})
    header = "symbol,effective_date,known_at_utc,status\n"
    path.write_text(header + "NVDA,2025-07-07,2025-07-03T17:00:01,listed\n")
    assert check_market_data(cfg)["status"] == "blocked"
    path.write_text(header + "NVDA,2025-07-07,2025-07-03T17:00:01Z,listed\n")
    report = check_market_data(cfg)
    assert not report["errors"]
    assert report["files"][str(path.resolve())] == hashlib.sha256(path.read_bytes()).hexdigest()
    a = QM_MVP()
    a._universe_filter_settings = lambda: {"exclude_otc": True}
    scan = dict(ticker="NVDA", day=date(2025, 7, 3), signal_day=date(2025, 7, 7), hist=pd.DataFrame(), close_value=100)
    a.listing_history = report["listings"]
    assert a._evaluate_universe_filters(**scan)[1] == "UNIVERSE_LISTING_UNKNOWN"
    path.write_text(header + "NVDA,2025-07-07,2025-07-03T17:00:00Z,listed\n")
    a.listing_history = check_market_data(cfg)["listings"]
    assert a._evaluate_universe_filters(**scan)[0]


def test_split_requires_supported_share_units_and_explicit_horizon(tmp_path):
    cfg = frozen_case(tmp_path, 1)
    archive = cfg.data.split_events_file
    manifest = cfg.data.parquet_root.parent.parent / "manifests/build_manifest.json"
    cfg = cfg.model_copy(update={"period": cfg.period.model_copy(update={"end_date": date(2018, 10, 25)})})
    archive.write_text("symbol,report_date,split_factor\nNVDA,2018-10-25,1:5\n")
    fields = json.loads(manifest.read_bytes())
    fields["split_events_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(fields))
    assert any("cash-in-lieu" in e for e in check_market_data(cfg)["errors"])
    fields["split_horizon_end_date"] = "2018-10-24"
    manifest.write_text(json.dumps(fields))
    assert any("exceeds build horizon" in e for e in check_market_data(cfg)["errors"])


@pytest.mark.parametrize(("day", "first"), [(9, 575), (12, 576), (16, 571), (18, 777)])
def test_market_wide_halts_never_mask_other_gaps(day, first):
    session = date(2020, 3, day)
    bars = set(range(570, 960)) - set(range(first, first + 14))
    row = session_row(session, bars, 1, [])
    assert row["halt_minutes"] == 14 and row["unresolved_minutes"] == 0 and row["halt_conflicts"] == 0
    assert session_row(session, bars - {first - 1}, 1, [])["unresolved_minutes"] == 1
    assert session_row(session, bars | {first}, 1, [])["halt_conflicts"] == 1


def test_frozen_chart_replays_recorded_price_units_only_for_new_run(tmp_path):
    from backtester.gui.services.market_data_service import MarketDataService

    cfg = frozen_case(tmp_path, 40)
    service = MarketDataService(parquet_base=cfg.data.parquet_root.parent)
    request = dict(
        symbol="NVDA",
        session="full",
        timeframe="5m",
        start=datetime(2018, 10, 24, 13, tzinfo=UTC),
        end=datetime(2018, 10, 24, 20, tzinfo=UTC),
    )
    for scale, price in [({}, 4.983), ({"NVDA": 40}, 199.32), ({}, 4.983)]:
        service.configure_split_adjustment(
            mode="none", split_events_file=None, adjust_volume=True, end_date=cfg.period.end_date, price_scales=scale
        )
        bars = service.load_bars(**request)
        assert bars.close.iloc[-1] == pytest.approx(price)
        assert bars.volume.iloc[0] * price == pytest.approx(19932)


def test_risk_and_strategy_controls_roundtrip_saved_config_and_sweep(tmp_path):
    from backtester.gui.pages.scenario_model import (
        SCENARIO_FIELD_MAP,
        apply_selected_values_to_row_state,
        build_effective_config,
        build_empty_single_values,
        default_row_states,
    )
    from backtester.gui.services.config_service import ConfigService
    from backtester.gui.state import init_app_state

    cfg = frozen_case(tmp_path, 1)
    ui = ConfigService(init_app_state(tmp_path / "out"))
    singles = build_empty_single_values(cfg)
    updates = {
        "execution.max_position_fraction": 0.2,
        "execution.max_overnight_fraction": 0.3,
        "execution.reserve_trading_costs": True,
        "setups.common_breakout.breakout_level_mode": "base",
        "setups.common_breakout.confirm_close": True,
        "setups.common_breakout.partial_exit_enabled": False,
        "setups.common_breakout.reentry_after_stop": True,
        "setups.common_breakout.breakeven_after_2r": True,
        "setups.episodic_pivot.reentry_after_stop": True,
        "setups.episodic_pivot.breakeven_after_2r": True,
        "setups.episodic_pivot.require_fresh_cross": True,
        "setups.episodic_pivot.opening_volume_basis": "same_window",
    }
    rows = default_row_states(cfg)
    for path, value in updates.items():
        apply_selected_values_to_row_state(SCENARIO_FIELD_MAP[path], rows[path], [value])
    updated = build_effective_config(cfg, rows, singles)
    assert updated.execution.max_position_fraction == 0.2 and updated.execution.reserve_trading_costs
    assert updated.setups.common_breakout.breakout_level_mode == "base"
    assert updated.setups.episodic_pivot.opening_volume_basis == "same_window"
    assert not updated.setups.common_breakout.partial_exit_enabled
    for setup in (updated.setups.common_breakout, updated.setups.episodic_pivot):
        assert setup.reentry_after_stop and setup.breakeven_after_2r
    assert ui.load_saved_config(ui.save_named_config("critique", updated)) == updated
    key = "execution.max_position_fraction"
    apply_selected_values_to_row_state(SCENARIO_FIELD_MAP[key], rows[key], [0.2, 0.3])
    assert rows[key].mode == "sweep" and rows[key].sweep_values == [0.2, 0.3]
    key = "setups.episodic_pivot.breakeven_after_2r"
    apply_selected_values_to_row_state(SCENARIO_FIELD_MAP[key], rows[key], [False, True])
    assert rows[key].mode == "sweep" and set(rows[key].sweep_values) == {False, True}
    assert cfg.execution.max_position_fraction is None and not cfg.setups.common_breakout.confirm_close


def test_legacy_scenario_id_and_new_switches(tmp_path):
    from backtester.experiment import canonical_json, experiment_id

    cfg = frozen_case(tmp_path, 1)
    old = cfg.model_dump(mode="json", exclude={"output", "runner", "run_name"})
    old["period"].pop("warmup")
    for key in ("quality_mode", "halts_file", "listing_history_file"):
        old["data"].pop(key)
    for key in ("max_position_fraction", "max_overnight_fraction", "reserve_trading_costs"):
        old["execution"].pop(key)
    for setup in old["setups"].values():
        setup.pop("reentry_after_stop")
        setup.pop("breakeven_after_2r")
    old["setups"]["common_breakout"].pop("formation_profile")
    for key in ("ma_alignment_mode", "breakout_level_mode", "confirm_close", "partial_exit_enabled"):
        old["setups"]["common_breakout"].pop(key)
    for key in ("opening_volume_mode", "opening_volume_basis", "require_fresh_cross"):
        old["setups"]["episodic_pivot"].pop(key)
    assert experiment_id(cfg) == hashlib.sha256(canonical_json(old).encode()).hexdigest()[:16]
    ids = {experiment_id(cfg)}
    for path, value in [
        ("data.listing_history_file", tmp_path / "venues.csv"),
        ("execution.max_position_fraction", 0.3),
        ("execution.max_overnight_fraction", 0.3),
        ("execution.reserve_trading_costs", True),
        ("setups.common_breakout.breakout_level_mode", "base"),
        ("setups.common_breakout.confirm_close", True),
        ("setups.episodic_pivot.opening_volume_basis", "same_window"),
        ("setups.episodic_pivot.require_fresh_cross", True),
        ("setups.common_breakout.reentry_after_stop", True),
        ("setups.common_breakout.breakeven_after_2r", True),
        ("setups.common_breakout.partial_exit_enabled", False),
        ("setups.episodic_pivot.reentry_after_stop", True),
        ("setups.episodic_pivot.breakeven_after_2r", True),
    ]:
        updated = cfg.model_dump()
        *parents, field = path.split(".")
        node = updated
        for parent in parents:
            node = node[parent]
        node[field] = value
        ids.add(experiment_id(RunConfig.model_validate(updated)))
    assert len(ids) == 14
