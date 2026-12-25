from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from backtester.analysis.market_data import history_sessions
from backtester.analysis.reference_windows import reference_settings
from backtester.config import RunConfig, SweepConfig
from backtester.engine.algorithm.exit_engine import PositionSnapshot, evaluate_daily_ma_exit
from backtester.engine.algorithm.policies import calc_position_size
from backtester.engine.algorithm.QM_MVP import QM_MVP
from backtester.engine.strategies.common_breakout import CommonBreakoutAdapter, CommonBreakoutParams, _rising_contact
from backtester.experiment import execution_evidence, experiment_id
from backtester.models import DailyScanContext
from backtester.sweep.grid import expand_sweep


def test_position_size_at_exact_decimal_boundary():
    assert calc_position_size(100_000, 20.42, 19.62, 0.01, 0, 10) == 1250
    assert calc_position_size(100_000, 20.4201, 19.62, 0.01, 0, 10) == 1249
    assert calc_position_size(100_000, 70.30, 69.495, 0.01, 0, 10) == 1242
    assert calc_position_size(20.42, 20.42, 20.40, 0.01, 0, 10) == 1


def config(variant="reference"):
    return RunConfig.model_validate(
        {
            "data": {"parquet_root": "bars/1m"},
            "universe": {"tickers": ["TEST"]},
            "period": {"start_date": "2025-06-03", "end_date": "2025-06-27"},
            "setups": reference_settings("both", variant),
        }
    )


def test_contact_must_be_in_consolidation_on_that_days_line_and_both_lines_must_rise():
    df = pd.DataFrame({"close": range(1, 31), "low": range(1, 31), "high": range(2, 32)}, dtype=float)
    df["trading_day"] = pd.bdate_range(end="2025-06-02", periods=30).date
    assert _rising_contact(df, [10, 20], 10) is None
    df.loc[20, "low"] = 16.5  # Exactly the mean of closes 12 through 21.
    assert _rising_contact(df, [10, 20], 10) == {
        "period": 10,
        "day": str(df.trading_day.iloc[20]),
        "average": 16.5,
    }
    assert _rising_contact(df, [10, 20], 9) is None
    assert _rising_contact(df.tail(28), [10, 20], 10) is None
    df.loc[9, "close"] = 30  # Today and 20 days ago are equal, so the SMA20 is flat.
    assert _rising_contact(df, [10, 20], 10) is None


def test_reference_floor_accepts_high_close_while_contact_rejects_flat_averages():
    dates = pd.bdate_range(end="2025-06-02", periods=103)
    df = pd.DataFrame({"ticker": "TEST", "trading_day": dates.date, "close": [10.0] * 83 + [16.0] * 20})
    df["open"] = df.close
    df["low"], df["high"], df["volume"] = df.close - 1, df.close + 1, 1_000_000
    df.loc[93:, "volume"] = 500_000
    df.loc[98:, "high"] = 16.25
    ctx = DailyScanContext(signal_day=date(2025, 6, 3), generated_at_utc=pd.Timestamp("2025-06-02T20:00Z"))
    assert CommonBreakoutAdapter().compute_setups(df, ctx)
    params = CommonBreakoutParams(ma_alignment_mode="rising_contact", ma_alignment_periods=[10, 20])
    assert not CommonBreakoutAdapter(params).compute_setups(df, ctx)
    df.loc[102, "close"] = 16.1
    (signal,) = CommonBreakoutAdapter(params).compute_setups(df, ctx)
    assert signal.metadata["rule_version"] == "common_breakout_v3_rising_contact"
    assert signal.metadata["ma_contact"]["period"] == 10


def test_contact_on_exact_high_with_full_lookback():
    closes = [i / 100 for i in range(370, 428)] + [i / 100 for i in range(565, 609)] + [6.04]
    days = pd.bdate_range(end="2025-06-02", periods=103)
    df = pd.DataFrame({"ticker": "TEST", "trading_day": days.date, "close": closes, "open": closes})
    widths = pd.Series([0.30] * 93 + [0.02] * 10)
    df["low"], df["high"] = (df.close - widths).round(2), (df.close + widths).round(2)
    df["volume"] = [1_000_000] * 93 + [680_000] * 10
    df.loc[93, "high"], df.loc[102, "high"] = 6.35, 6.04
    ctx = DailyScanContext(signal_day=date(2025, 6, 3), generated_at_utc=pd.Timestamp("2025-06-02T20:00Z"))
    params = CommonBreakoutParams(ma_alignment_mode="rising_contact", ma_alignment_periods=[10, 20])
    (signal,) = CommonBreakoutAdapter(params).compute_setups(df, ctx)
    assert signal.metadata["ma_contact"] == {"period": 10, "day": "2025-06-02", "average": 6.04}
    df.loc[102, "low"], df.loc[102, "high"] = 6.04, 6.06
    assert _rising_contact(df, [10, 20], 10)["average"] == 6.04
    df.loc[102, ["low", "open", "close"]] = 6.0401
    assert _rising_contact(df, [10, 20], 10) is None


def test_daily_exit_requires_strictly_lower_close_and_strictly_higher_pivot_average():
    day = date(2025, 7, 3)
    position = PositionSnapshot(
        "case", "TEST", 10, 6.08, date(2025, 6, 25), "episodic_pivot", 6.02, 6.02, False, "2025-06-24", "2025-06-25", 10
    )
    df = pd.DataFrame(
        {
            "trading_day": pd.bdate_range(end=day, periods=10).date,
            "close": [5.98, 5.99, 6.00, 6.01, 6.02, 6.03, 6.04, 6.05, 6.06, 6.02],
        }
    )
    assert evaluate_daily_ma_exit(position, df, day) is None
    # Keep the sum at 60.20, but put the last close below the average.
    df.loc[[0, 9], "close"] = [5.99, 6.01]
    assert evaluate_daily_ma_exit(position, df, day, trailing_switch_mode="ma_above_initial_stop") is None
    df.loc[0, "close"] = 5.9901
    df.loc[10] = [date(2025, 7, 7), 2.00]
    plan = evaluate_daily_ma_exit(position, df, day, trailing_switch_mode="ma_above_initial_stop")
    assert plan.reason == "daily_ma_exit" and plan.qty == 10
    assert plan.signal_ts_utc == pd.Timestamp("2025-07-03T17:00:00Z")
    df.loc[1, "close"] = float("nan")
    assert evaluate_daily_ma_exit(position, df, day) is None


@pytest.mark.parametrize(("multiple", "entry"), [(1.0, 28.60), (1.5, 29.30)])
def test_pivot_hard_cap_accepts_exact_distance_only_up_to_limit(multiple, entry):
    algo = QM_MVP.__new__(QM_MVP)
    history = pd.DataFrame({"high": [25.40] * 63, "low": [24.00] * 63, "close": [25.0] * 63})
    algo._daily_history_before = lambda *_: history
    algo._cap_params_for_setup = lambda *_: (14, 21, multiple)

    def check(price):
        return algo._evaluate_stop_cap(
            ticker="TEST",
            today=date(2025, 6, 3),
            setup_type="episodic_pivot",
            stop_cap_mode="hard",
            entry_price=price,
            stop_price=27.20,
        )

    assert check(entry)["decision"] == "pass"
    breach = check(round(entry + 0.0001, 4))
    assert breach["code"] == "STOP_CAP_BREACH"
    assert breach["evidence"]["atr"] == breach["evidence"]["adr"] == 1.4
    # The 14-day ATR becomes the smaller reference, now just below the risk.
    history.loc[62, "high"] = 25.3999
    assert check(entry)["code"] == "STOP_CAP_BREACH"


def test_pivot_atr_includes_a_real_flat_session():
    algo = QM_MVP.__new__(QM_MVP)
    history = pd.DataFrame({"high": [25.40] * 63, "low": [24.00] * 63, "close": [25.0] * 63})
    history.loc[62, ["high", "low"]] = 25.0
    algo._daily_history_before = lambda *_: history
    algo._cap_params_for_setup = lambda *_: (14, 21, 1)
    result = algo._evaluate_stop_cap(
        ticker="TEST",
        today=date(2025, 6, 3),
        setup_type="episodic_pivot",
        stop_cap_mode="hard",
        entry_price=28.52,
        stop_price=27.20,
    )
    assert result["decision"] == "block"
    assert result["evidence"]["atr"] == 1.30
    assert result["evidence"]["adr"] == pytest.approx(28 / 21)


def activation(volumes, *, step=1, mode="by_deadline", gap_open=11, previous=10):
    algo = QM_MVP.__new__(QM_MVP)
    algo._bar_step_minutes = step
    algo.opening_context_by_ticker = {}
    algo._get_previous_day_row = lambda *_: {"close": previous}
    algo._adv20_volume = lambda *_: 1000
    intent = SimpleNamespace(
        metadata={
            "min_gap_pct": 10,
            "opening_volume_window_minutes": 20,
            "min_opening_volume_ratio": 1.0,
            "opening_volume_mode": mode,
        }
    )
    start = datetime(2025, 6, 3, 9, 30)
    results = []
    for i, volume in enumerate(volumes, 1):
        if volume is None:
            continue
        results.append(
            algo._evaluate_ep_activation_proxy(
                ticker="TEST",
                intent=intent,
                now_est=start + timedelta(minutes=i * step),
                bar=SimpleNamespace(Open=gap_open, Volume=volume),
            )
        )
    return results


def test_deadline_uses_only_completed_volume_and_ignores_later_minutes():
    values = [999, 1] + [0] * 18
    results = activation(values)
    assert results[0]["status"] == "pending" and results[1]["status"] == "pass"
    assert results[1]["evidence"]["observed_minutes"] == 2
    assert activation(values, mode="window_end")[1]["status"] == "pending"
    assert activation(values, mode="window_end")[-1]["status"] == "pass"
    assert activation([50] * 20)[-1]["status"] == "pass"
    assert activation([49] * 20 + [5000])[-1]["code"] == "EP_OPENING_VOLUME_RATIO_UNDER_MIN"
    assert activation([1, None, 2000])[-1]["code"] == "EP_OPENING_GAP"
    assert activation([500, 500], step=5)[-1]["evidence"]["observed_minutes"] == 10
    assert activation([2000], gap_open=10.99)[-1]["code"] == "EP_GAP_UNDER_MIN"
    assert activation([2000], gap_open=5.72, previous=5.2)[-1]["status"] == "pass"
    assert activation([2000], gap_open=5.7199, previous=5.2)[-1]["code"] == "EP_GAP_UNDER_MIN"


def test_variant_settings_saved_scenario_and_rule_evidence(tmp_path):
    from backtester.gui.pages.scenario_model import (
        build_effective_config,
        build_empty_single_values,
        default_row_states,
        serialize_row_states,
        validated_scenario,
    )
    from backtester.gui.services.config_service import ConfigService
    from backtester.gui.state import init_app_state

    old, new = config(), config("wp9")
    assert experiment_id(old) != experiment_id(new)
    service = ConfigService(init_app_state(tmp_path / "out"))
    assert service.load_saved_config(service.save_named_config("wp9", new)) == new
    for cfg in (old, new):
        base = cfg.model_dump(mode="json")
        rows = serialize_row_states(default_row_states(cfg))
        if cfg is old:
            for name, field in (("common_breakout", "ma_alignment_mode"), ("episodic_pivot", "opening_volume_mode")):
                del base["setups"][name][field]
                rows.pop(f"setups.{name}.{field}", None)
        restored = validated_scenario(
            {
                "schema_version": "3.0.0",
                "base_config": base,
                "rows": rows,
                "single_values": build_empty_single_values(cfg),
                "name_template": "case_{index}",
            }
        )
        assert build_effective_config(restored["base_config"], restored["row_states"], restored["single_values"]) == cfg
    evidence = execution_evidence(tmp_path, new, ["TEST"], "image", {}, source={"revision": "test"})
    assert evidence["rules"] == {
        "common_breakout": "common_breakout_v3_rising_contact",
        "episodic_pivot": "episodic_pivot_v3_by_deadline",
    }
    data = new.model_dump()
    data["setups"]["common_breakout"]["ma_alignment_periods"] = [100]
    assert history_sessions(RunConfig.model_validate(data)) == 139
    data["setups"]["episodic_pivot"]["ah_pm_mode"] = "full"
    with pytest.raises(ValueError, match="regular-session"):
        RunConfig.model_validate(data)
    sweep = SweepConfig(
        base_config=tmp_path, grid={"values": {"setups.common_breakout.ma_alignment_tolerance_pct": [1, 2]}}
    )
    with pytest.raises(ValueError, match="Inactive"):
        expand_sweep(sweep, new)
