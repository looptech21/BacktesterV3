from datetime import UTC, date, datetime

import pandas as pd
import pytest

from backtester.analysis.market_data import history_dates, setup_history_sessions
from backtester.config import RunConfig, SweepConfig
from backtester.engine.strategies.common_breakout import CommonBreakoutAdapter, CommonBreakoutParams, rule_version
from backtester.engine.strategies.formation import BITS, FILTERS, HISTORY, LENGTHS, PROFILES, Formation, measure
from backtester.experiment import experiment_id
from backtester.gui.pages.scenario_model import (
    SCENARIO_FIELD_MAP,
    build_empty_single_values,
    default_row_states,
    serialize_row_states,
    validated_scenario,
)
from backtester.models import DailyScanContext
from backtester.sweep.grid import expand_sweep

DAY = date(2024, 1, 2)
DATES = history_dates(DAY, HISTORY)
CTX = DailyScanContext(signal_day=DAY, generated_at_utc=datetime(2023, 12, 29, 21, tzinfo=UTC))


def adapter(profile, mode="high_20"):
    return CommonBreakoutAdapter(
        CommonBreakoutParams(
            formation_profile=profile,
            breakout_level_mode=mode,
            ma_alignment_mode="rising_contact",
            ma_alignment_periods=[10, 20],
            entry_ladder_minutes=[5],
        )
    )


def fixture():
    # 10-day base at 156. First half broader than the second, contacting the SMA10.
    frame = pd.DataFrame(
        dict(ticker="ABC", trading_day=DATES, open=100.0, high=101.0, low=99.0, close=100.0, volume=100.0)
    )
    frame.loc[HISTORY - 10 :, ["open", "high", "low", "close", "volume"]] = [155, 159, 150, 155, 70]
    frame.loc[HISTORY - 5 :, ["open", "high", "low", "close"]] = [156, 157, 154, 156]
    frame.loc[HISTORY - 10, "high"] = 160
    frame.loc[HISTORY - 17, "high"] = 170
    return frame


def test_wp9_and_control_change_level_independently():
    df = fixture()
    evidence = {}
    (original,) = adapter("legacy", "opening").compute_setups(df, CTX)
    assert original.metadata["cons_len"] == 10
    for mode in ("opening", "base", "high_20"):
        (signal,) = adapter("wp9", mode).compute_setups(df, CTX, evidence=evidence)
        assert signal.breakout_level == (170 if mode == "high_20" else original.breakout_level)
        assert signal.metadata["cons_len"] == 10 and evidence["selected"] == 10
        assert evidence["anchor"] == 17 and len(evidence["failed_masks_from_4_days"]) == 57
    df["volume"] = 100
    assert not adapter("wp9").compute_setups(df, CTX, evidence=evidence)
    assert not evidence["accepted"] and "volume" in evidence["anchor_failures"]
    assert adapter("without_volume").compute_setups(df, CTX)
    assert not adapter("only_volume").compute_setups(df, CTX)
    assert adapter("control").compute_setups(df, CTX)[0].breakout_level == 170


@pytest.mark.parametrize("name", FILTERS)
def test_all_masks_isolate_the_named_condition_and_search_every_length(name):
    flags = [sum(BITS.values())] * len(LENGTHS)
    flags[LENGTHS.index(12)] = BITS[name]
    result = Formation(12, tuple(flags))
    assert result.select("wp9") is None
    assert result.select("control") == 12
    assert result.select("only_" + name) is None
    assert result.select("without_" + name) == 12
    for other in set(FILTERS) - {name}:
        assert result.select("only_" + other) == 12
        assert result.select("without_" + other) is None
    flags[LENGTHS.index(40)] = 0
    assert Formation(12, tuple(flags)).select("wp9") == 40


def test_anchor_ties_exact_return_and_contact_independent_of_slope():
    high, low, close, volume = ([x] * HISTORY for x in (101, 99, 100, 100))
    high[-40] = high[-15] = 180
    close[-1] = high[-1] = 140
    result = measure(high, low, close, volume)
    assert result.anchor == 15
    assert result.select("only_return") == 15
    assert result.select("only_rising") == 15
    assert result.select("only_min_days") == result.select("only_max_days") == 15
    high[-1] = 180
    close[-1] = 100
    result = measure(high, low, close, volume)
    assert result.anchor == 4
    assert result.select("only_min_days") is None
    assert result.select("only_return") is None
    assert result.select("only_rising") is None
    assert result.select("only_contact") == 4
    high[-1] = high[-15] = high[-40] = 101
    high[-41] = 120
    assert measure(high, low, close, volume).select("only_max_days") is None


def test_incomplete_history_is_as_of_scan():
    df = fixture()
    study = adapter("control")
    assert study.compute_setups(df, CTX, incomplete={DAY, date(2024, 1, 5)})
    assert not study.compute_setups(df, CTX, incomplete={DATES[-1]})
    assert not study.compute_setups(df.iloc[1:], CTX)
    df.loc[1, "trading_day"] = DATES[0]
    assert not study.compute_setups(df, CTX)
    df.loc[1, "trading_day"] = DAY
    with pytest.raises(ValueError, match="future"):
        study.compute_setups(df, CTX)


def config(**extra):
    return RunConfig.model_validate(
        {
            "period": {"start_date": DAY, "end_date": "2024-02-01", "warmup": True},
            "data": {"parquet_root": "bars/5m"},
            "universe": {"tickers": ["ABC"]},
            "setups": {
                "episodic_pivot": {"enabled": False},
                "common_breakout": dict(
                    entry_ladder_minutes=[5],
                    breakout_level_mode="high_20",
                    ma_alignment_mode="rising_contact",
                    ma_alignment_periods=[10, 20],
                )
                | extra,
            },
        }
    )


def test_profiles_are_sweepable_and_old_scenarios_load():
    cfg = config()
    path = "setups.common_breakout.formation_profile"
    assert SCENARIO_FIELD_MAP[path].allowed_values == ["legacy", *PROFILES]
    assert setup_history_sessions(cfg.setups) == 21
    grid = SweepConfig(base_config="inline", grid={"values": {path: list(PROFILES)}})
    configs = [case for _, _, case in expand_sweep(grid, cfg)]
    assert {setup_history_sessions(c.setups) for c in configs} == {HISTORY}
    assert len({experiment_id(c) for c in [cfg, *configs]}) == len(PROFILES) + 1
    assert len({rule_version(c.setups.common_breakout) for c in configs}) == len(PROFILES)
    for case in (cfg, configs[-1]):
        saved = dict(
            schema_version="3.0.0",
            base_config=case.model_dump(mode="json"),
            rows=serialize_row_states(default_row_states(case)),
            single_values=build_empty_single_values(case),
            name_template="scenario_{index03}",
        )
        if case is cfg:
            del saved["base_config"]["setups"]["common_breakout"]["formation_profile"]
            del saved["rows"][path]
        assert validated_scenario(saved)["base_config"] == case


@pytest.mark.parametrize(
    "extra",
    [
        {"min_3m_return_pct": None},
        {"entry_ladder_minutes": [1, 5]},
        {"reentry_after_stop": True},
        {"ma_alignment_periods": [20, 50]},
        {"breakout_level_mode": "base"},
        {"confirm_close": True},
    ],
)
def test_conflicting_controls_rejected(extra):
    with pytest.raises(ValueError, match="WP14"):
        config(formation_profile="only_depth", **extra)
