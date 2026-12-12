from __future__ import annotations

from pathlib import Path

import pytest

from backtester.config import RunConfig
from backtester.gui.pages.sweep_page import (
    SWEEP_PARAM_SPECS,
    SweepRowState,
    _default_row_states,
    _load_row_states_from_draft,
    apply_selected_values_to_row_state,
    build_grid_values,
    collect_off_row_labels,
    coerce_param_value,
    derive_mode_label_and_count,
    ensure_registry_complete,
    effective_row_options,
    normalize_multi_select_value,
    render_name_template,
    scenario_count,
    scenario_count_expression,
    validate_name_template,
)


def _spec(path: str):
    return next(spec for spec in SWEEP_PARAM_SPECS if spec.path == path)


def _sample_config(tmp_path: Path) -> RunConfig:
    return RunConfig.model_validate(
        {
            "run_name": "gui_test",
            "period": {"start_date": "2020-01-01", "end_date": "2020-01-31"},
            "data": {"parquet_root": str(tmp_path / "parquet")},
            "universe": {"mode": "custom_list", "tickers": ["AAPL"]},
            "output": {"dir": str(tmp_path / "outputs")},
        }
    )


def test_validate_name_template_accepts_index_tokens_only() -> None:
    ok, message = validate_name_template("scenario_{index03}")
    assert ok is True
    assert message == ""

    ok2, message2 = validate_name_template("run_{index}")
    assert ok2 is True
    assert message2 == ""


def test_validate_name_template_rejects_unknown_tokens() -> None:
    ok, message = validate_name_template("scenario_{foo}_{index03}")
    assert ok is False
    assert "foo" in message


def test_render_name_template_renders_expected_name() -> None:
    assert render_name_template("scenario_{index03}", 7) == "scenario_007"
    assert render_name_template("scenario_{index}", 7) == "scenario_7"


def test_build_grid_values_respects_off_lock_sweep_modes() -> None:
    row_states = {
        "execution.max_positions": SweepRowState(mode="off", lock_value=10, sweep_values=[]),
        "execution.risk_per_trade": SweepRowState(mode="lock", lock_value=0.01, sweep_values=[]),
        "execution.slippage_bps": SweepRowState(mode="sweep", lock_value=5.0, sweep_values=[2.0, 5.0, 10.0]),
    }
    grid, errors, sweep_lengths, lock_count = build_grid_values(row_states)

    assert errors == []
    assert lock_count == 1
    assert sweep_lengths == [3]
    assert grid == {
        "execution.risk_per_trade": [0.01],
        "execution.slippage_bps": [2.0, 5.0, 10.0],
    }
    assert scenario_count(grid) == 3
    assert scenario_count_expression(sweep_lengths, lock_count, 3) == "3 = 3 scenarios"


def test_build_grid_values_requires_values_for_active_modes() -> None:
    row_states = {
        "execution.risk_per_trade": SweepRowState(mode="lock", lock_value=None, sweep_values=[]),
        "execution.slippage_bps": SweepRowState(mode="sweep", lock_value=5.0, sweep_values=[]),
    }
    grid, errors, sweep_lengths, lock_count = build_grid_values(row_states)

    assert grid == {}
    assert lock_count == 0
    assert sweep_lengths == []
    assert errors == []


def test_coerce_param_value_is_type_strict_and_curated() -> None:
    int_spec = _spec("execution.max_positions")
    float_spec = _spec("execution.risk_per_trade")
    enum_spec = _spec("setups.episodic_pivot.trailing_switch_mode")

    assert coerce_param_value(int_spec, 5.0) == 5
    assert coerce_param_value(float_spec, "0.015") == 0.015
    assert coerce_param_value(enum_spec, "ma_above_initial_stop") == "ma_above_initial_stop"

    with pytest.raises(ValueError, match="unsupported option"):
        coerce_param_value(int_spec, 13)
    with pytest.raises(ValueError, match="unsupported option"):
        coerce_param_value(float_spec, 0.123)


def test_derive_mode_label_and_count_tracks_auto_mode() -> None:
    spec = _spec("execution.slippage_bps")
    row = SweepRowState(mode="off", lock_value=None, sweep_values=[])
    options = effective_row_options(spec, row_state=row)

    mode, label, count = derive_mode_label_and_count(spec, row, allowed_values=options)
    assert (mode, label, count) == ("off", "OFF (0)", 0)

    apply_selected_values_to_row_state(spec, row, [5.0], allowed_values=options)
    mode, label, count = derive_mode_label_and_count(spec, row, allowed_values=options)
    assert (mode, label, count) == ("lock", "LOCK (1)", 1)

    apply_selected_values_to_row_state(spec, row, [2.5, 5.0], allowed_values=options)
    mode, label, count = derive_mode_label_and_count(spec, row, allowed_values=options)
    assert (mode, label, count) == ("sweep", "SWEEP (2)", 2)


def test_default_row_states_prefill_baseline_as_lock(tmp_path: Path) -> None:
    config = _sample_config(tmp_path)
    states = _default_row_states(config)
    row = states["execution.max_positions"]
    assert row.mode == "lock"
    assert row.lock_value == config.execution.max_positions
    assert row.sweep_values == []


def test_effective_row_options_include_baseline_outside_curated() -> None:
    spec = _spec("execution.max_positions")
    options = effective_row_options(spec, baseline_value=13, row_state=SweepRowState(mode="off"))
    assert 13 in options


def test_collect_off_row_labels_returns_matching_labels() -> None:
    row_states = {
        "execution.max_positions": SweepRowState(mode="off", lock_value=None, sweep_values=[]),
        "execution.risk_per_trade": SweepRowState(mode="lock", lock_value=0.01, sweep_values=[]),
    }
    labels = collect_off_row_labels(row_states)
    assert "Max Positions" in labels
    assert "Risk / Trade" not in labels


def test_normalize_multi_select_value_handles_common_shapes() -> None:
    assert normalize_multi_select_value([1, 2]) == [1, 2]
    assert normalize_multi_select_value((1, 2)) == [1, 2]
    assert normalize_multi_select_value({1, 2}) in ([1, 2], [2, 1])
    assert normalize_multi_select_value(None) == []
    assert normalize_multi_select_value("") == []
    assert normalize_multi_select_value(5) == [5]


def test_registry_complete_and_curated_for_sweep_fields() -> None:
    ok, message = ensure_registry_complete()
    assert ok, message
    assert SWEEP_PARAM_SPECS
    assert all((spec.allowed_values is not None and len(spec.allowed_values) >= 1) for spec in SWEEP_PARAM_SPECS)


def test_scenario_count_baseline_only_is_one() -> None:
    assert scenario_count({}) == 1
    assert scenario_count_expression([], 0, 1) == "baseline-only = 1 scenario"


def test_legacy_draft_schema_is_ignored_and_defaults_loaded(tmp_path: Path) -> None:
    config = _sample_config(tmp_path)
    legacy_payload = {
        "schema_version": "2.0.0",
        "rows": {"execution.max_positions": {"mode": "off", "lock_value": None, "sweep_values": []}},
    }
    states = _load_row_states_from_draft(config=config, payload=legacy_payload)
    assert states["execution.max_positions"].mode == "lock"
