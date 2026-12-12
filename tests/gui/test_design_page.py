from __future__ import annotations

from backtester.gui.pages.design_page import (
    has_any_sweep_values,
    sync_rows_from_baseline_preserve_modes,
)
from backtester.gui.pages.sweep_page import SweepRowState


def test_has_any_sweep_values_detects_present_values() -> None:
    row_states = {
        "execution.max_positions": SweepRowState(mode="off", lock_value=10, sweep_values=[]),
        "execution.risk_per_trade": SweepRowState(mode="sweep", lock_value=0.01, sweep_values=[0.005, 0.01]),
    }
    assert has_any_sweep_values(row_states) is True


def test_has_any_sweep_values_false_when_all_empty() -> None:
    row_states = {
        "execution.max_positions": SweepRowState(mode="off", lock_value=10, sweep_values=[]),
        "execution.risk_per_trade": SweepRowState(mode="lock", lock_value=0.01, sweep_values=[]),
    }
    assert has_any_sweep_values(row_states) is False


def test_sync_rows_from_baseline_preserves_modes_and_clears_sweeps() -> None:
    row_states = {
        "setups.common_breakout.orh_window_minutes": SweepRowState(mode="off", lock_value=5, sweep_values=[]),
        "execution.risk_per_trade": SweepRowState(mode="lock", lock_value=0.01, sweep_values=[]),
        "execution.max_positions": SweepRowState(mode="sweep", lock_value=5, sweep_values=[5, 7, 9]),
    }
    base_dict = {
        "setups": {"common_breakout": {"orh_window_minutes": 7}},
        "execution": {"risk_per_trade": 0.02, "max_positions": 12},
    }

    sync_rows_from_baseline_preserve_modes(row_states, base_dict)

    assert row_states["setups.common_breakout.orh_window_minutes"].mode == "lock"
    assert row_states["execution.risk_per_trade"].mode == "lock"
    assert row_states["execution.max_positions"].mode == "lock"

    assert row_states["setups.common_breakout.orh_window_minutes"].lock_value == 7
    assert row_states["execution.risk_per_trade"].lock_value == 0.02
    assert row_states["execution.max_positions"].lock_value == 12

    assert row_states["setups.common_breakout.orh_window_minutes"].sweep_values == []
    assert row_states["execution.risk_per_trade"].sweep_values == []
    assert row_states["execution.max_positions"].sweep_values == []


def test_scenario_load_validates_all_rows_and_single_values_before_replace(tmp_path):
    import copy

    import pytest

    from backtester.config import RunConfig
    from backtester.gui.pages.scenario_model import (
        build_empty_single_values,
        default_row_states,
        serialize_row_states,
        validated_scenario,
    )

    config = RunConfig.model_validate(
        {
            "data": {"parquet_root": str(tmp_path / "bars/1m")},
            "period": {"start_date": "2025-07-01", "end_date": "2025-07-30"},
            "universe": {"tickers": ["QBTS"]},
        }
    )
    payload = {
        "schema_version": "3.0.0",
        "base_config": config.model_dump(mode="json"),
        "name_template": "test_{index}",
        "rows": serialize_row_states(default_row_states(config)),
        "single_values": build_empty_single_values(config),
    }
    active = validated_scenario(payload)
    for path, value in [
        (["base_config", "execution", "slipage_bps"], 12),
        (["rows", "execution.max_positions", "lock_value"], 1.8),
        (["rows", "execution.slippage_bps", "mode"], "unknown"),
        (["single_values", "period.start_date"], "2028-01-01"),
        (["single_values", "fiction"], "bad"),
        (["rows", "execution.max_positions"], {"mode": "sweep", "sweep_values": [5, -1]}),
    ]:
        raw = copy.deepcopy(payload)
        dest = raw
        for key in path[:-1]:
            dest = dest[key]
        dest[path[-1]] = value
        with pytest.raises(ValueError):
            validated_scenario(raw)
        assert active == validated_scenario(payload)
