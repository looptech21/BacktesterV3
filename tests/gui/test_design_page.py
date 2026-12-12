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
