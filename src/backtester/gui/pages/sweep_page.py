"""Compatibility re-exports for sweep helpers and legacy /sweep page hook."""

from __future__ import annotations

from typing import Any

from backtester.config import RunConfig
from backtester.gui.pages.scenario_model import (
    CURATED_SWEEP_VALUES,
    DEFAULT_NAME_TEMPLATE,
    GROUP_ORDER,
    MAX_COMBOS,
    SCENARIO_FIELD_MAP,
    SCENARIO_FIELD_SPECS,
    SECTION_ORDER,
    SWEEP_PARAM_SPECS,
    WARN_COMBOS,
    GeneratedSweepBatch,
    ScenarioFieldSpec,
    SweepRowState,
    apply_selected_values_to_row_state,
    build_effective_config,
    build_empty_single_values,
    build_grid_values,
    build_preview_rows,
    coerce_param_value,
    collect_off_row_labels,
    config_fingerprint,
    decode_option_value,
    default_row_states,
    derive_mode_label_and_count,
    effective_row_options,
    encode_option_value,
    ensure_registry_complete,
    format_value,
    get_nested,
    guard_errors_for_rows,
    has_any_sweep_values,
    load_row_states_from_payload,
    mode_badge_classes,
    normalize_multi_select_value,
    option_tokens_map,
    render_name_template,
    scenario_count,
    scenario_count_expression,
    scenario_draft_key,
    selected_values_from_row_state,
    serialize_row_states,
    set_nested,
    sync_rows_from_baseline_to_lock,
    validate_name_template,
)

# Backward-compatible aliases used in tests/importers.
SweepParamSpec = ScenarioFieldSpec


def _default_row_states(config: RunConfig) -> dict[str, SweepRowState]:
    return default_row_states(config)


def _serialize_row_states(row_states: dict[str, SweepRowState]) -> dict[str, Any]:
    return serialize_row_states(row_states)


def _load_row_states_from_draft(*, config: RunConfig, payload: dict[str, Any] | None) -> dict[str, SweepRowState]:
    return load_row_states_from_payload(config=config, payload=payload)


def _config_fingerprint(config: RunConfig) -> str:
    return config_fingerprint(config)


def _draft_key(base_config_fingerprint: str) -> str:
    return scenario_draft_key(base_config_fingerprint)


def render_sweep_page(state, backtest_service) -> None:  # pragma: no cover - route alias only
    from backtester.gui.pages.design_page import render_design_page
    from backtester.gui.services.config_service import ConfigService

    config_service = ConfigService(state)
    render_design_page(state, config_service, backtest_service, initial_section="sweep")


__all__ = [
    "CURATED_SWEEP_VALUES",
    "DEFAULT_NAME_TEMPLATE",
    "GROUP_ORDER",
    "MAX_COMBOS",
    "SCENARIO_FIELD_MAP",
    "SCENARIO_FIELD_SPECS",
    "SECTION_ORDER",
    "SWEEP_PARAM_SPECS",
    "WARN_COMBOS",
    "GeneratedSweepBatch",
    "ScenarioFieldSpec",
    "SweepParamSpec",
    "SweepRowState",
    "_config_fingerprint",
    "_default_row_states",
    "_draft_key",
    "_load_row_states_from_draft",
    "_serialize_row_states",
    "apply_selected_values_to_row_state",
    "build_effective_config",
    "build_empty_single_values",
    "build_grid_values",
    "build_preview_rows",
    "coerce_param_value",
    "collect_off_row_labels",
    "decode_option_value",
    "derive_mode_label_and_count",
    "effective_row_options",
    "encode_option_value",
    "ensure_registry_complete",
    "format_value",
    "get_nested",
    "guard_errors_for_rows",
    "has_any_sweep_values",
    "mode_badge_classes",
    "normalize_multi_select_value",
    "option_tokens_map",
    "render_name_template",
    "render_sweep_page",
    "scenario_count",
    "scenario_count_expression",
    "scenario_draft_key",
    "selected_values_from_row_state",
    "serialize_row_states",
    "set_nested",
    "sync_rows_from_baseline_to_lock",
    "validate_name_template",
]
