"""Unified scenario workbench: one panel for baseline + sweep."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from nicegui import background_tasks, events, ui

from backtester.config import RunConfig, SweepConfig, SweepGridConfig, load_run_config
from backtester.engine.market_check import check_scenarios
from backtester.gui.components.data_quality import show_check
from backtester.gui.pages.scenario_model import (
    DEFAULT_NAME_TEMPLATE,
    MAX_COMBOS,
    SCENARIO_FIELD_SPECS,
    SECTION_ORDER,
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
    format_value,
    get_nested,
    guard_errors_for_rows,
    mode_badge_classes,
    normalize_multi_select_value,
    option_tokens_map,
    render_name_template,
    scenario_count,
    scenario_count_expression,
    scenario_draft_key,
    selected_values_from_row_state,
    serialize_row_states,
    sync_rows_from_baseline_to_lock,
    validate_name_template,
    validated_scenario,
)
from backtester.gui.pages.scenario_model import has_any_sweep_values as _has_any_sweep_values
from backtester.gui.services.backtest_service import BacktestService
from backtester.gui.services.config_service import ConfigService
from backtester.gui.state import AppState
from backtester.io_utils import read_json
from backtester.sweep.grid import expand_sweep


def has_any_sweep_values(row_states: dict[str, SweepRowState]) -> bool:
    return _has_any_sweep_values(row_states)


def sync_rows_from_baseline_preserve_modes(row_states: dict[str, SweepRowState], base_dict: dict[str, Any]) -> None:
    sync_rows_from_baseline_to_lock(row_states, base_dict)


def _load_run_config_from_run_dir(run_dir: Path) -> RunConfig | None:
    path = Path(run_dir) / "run_config.json"
    if not path.exists():
        return None
    try:
        raw = read_json(path)
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    try:
        return RunConfig.model_validate(raw)
    except Exception:
        return None


def _recent_config_options(backtest_service: BacktestService) -> dict[str, str]:
    options: dict[str, str] = {}
    runs = backtest_service.list_runs(limit=300)
    for run in runs:
        if not run.run_dir:
            continue
        run_dir = Path(run.run_dir)
        config_path = run_dir / "run_config.json"
        if not config_path.exists():
            continue
        key = str(run_dir)
        created = str(run.created_at)[:19].replace("T", " ")
        options[key] = f"{run.run_name} ({created})"
    return options


def render_design_page(
    state: AppState,
    config_service: ConfigService,
    backtest_service: BacktestService,
    *,
    initial_section: Literal["configure", "sweep"] = "configure",
) -> None:
    initial_config = state.get_current_config() or config_service.build_default_config()
    state.set_current_config(initial_config)

    page_state: dict[str, Any] = {
        "base_config": initial_config,
        "base_config_fingerprint": config_fingerprint(initial_config),
        "row_states": default_row_states(initial_config),
        "single_values": build_empty_single_values(initial_config),
        "generated_batch": None,
        "base_source_mode": "current",
        "base_source_ref": None,
    }

    with ui.column().classes("w-full max-w-[1400px] mx-auto gap-4 p-4"):
        ui.label("Scenario Workbench").classes("text-3xl font-bold")
        engine_status = ui.label("Checking Docker Linux engine...")

        async def refresh_engine_status() -> None:
            ready, message = await asyncio.to_thread(backtest_service.probe_docker)
            engine_status.set_text(message)
            engine_status.classes(remove="text-positive text-warning", add="text-positive" if ready else "text-warning")

        ui.timer(0.1, refresh_engine_status, once=True)
        ui.label("One place to configure parameters, design sweeps, preview scenarios, and run.").classes(
            "text-slate-500"
        )

        with ui.card().classes("w-full"):
            ui.label("Workflow").classes("text-lg font-semibold")
            with ui.row().classes("w-full gap-2"):
                ui.button(
                    "1) Sources",
                    on_click=lambda: ui.run_javascript(
                        "document.getElementById('step-sources')?.scrollIntoView({behavior:'smooth', block:'start'});"
                    ),
                ).props("outline")
                ui.button(
                    "2) Scenario Panel",
                    on_click=lambda: ui.run_javascript(
                        "document.getElementById('step-scenario')?.scrollIntoView({behavior:'smooth', block:'start'});"
                    ),
                ).props("outline")
                ui.button(
                    "3) Preview",
                    on_click=lambda: ui.run_javascript(
                        "document.getElementById('step-preview')?.scrollIntoView({behavior:'smooth', block:'start'});"
                    ),
                ).props("outline")
                ui.button(
                    "4) Run",
                    on_click=lambda: ui.run_javascript(
                        "document.getElementById('step-run')?.scrollIntoView({behavior:'smooth', block:'start'});"
                    ),
                ).props("outline")

        sources_card = ui.card().classes("w-full")
        sources_card.props("id=step-sources")
        with sources_card:
            ui.label("Step 1 - Sources & Persistence").classes("text-lg font-semibold")

            with ui.card().classes("w-full"):
                ui.label("Base Config Source").classes("text-base font-semibold")
                with ui.row().classes("w-full gap-3 items-end"):
                    source_mode = ui.select(
                        options={"current": "Current Session", "recent": "Recent Run Config", "yaml": "YAML Path"},
                        value="current",
                        label="Source",
                    ).classes("min-w-[220px]")
                    recent_select = ui.select(label="Recent Run", options={}).classes("min-w-[420px]")
                    yaml_path_input = ui.input(label="YAML Path", placeholder="/path/to/config.yaml").classes(
                        "min-w-[420px]"
                    )
                    load_source_button = ui.button("Load Base Config", icon="download").props("color=primary")
                    restore_draft_button = ui.button("Restore draft", icon="restore")
                    qm_preset_button = ui.button("Load Official QM Preset", icon="star").props("color=secondary")
                base_status = ui.label("Using current session config.").classes("text-slate-500")

            with ui.card().classes("w-full"), ui.row().classes("w-full items-end gap-3"):
                saved_select = ui.select(label="Saved Configs", options={}).classes("min-w-[320px]")
                save_name = ui.input("Save Config Name", value=initial_config.run_name).classes("min-w-[220px]")
                ui.space()
                refresh_saved_button = ui.button("Refresh").props("flat")
                load_saved_button = ui.button("Load Config").props("color=primary")
                save_button = ui.button("Save Config").props("color=secondary")

            with ui.card().classes("w-full"), ui.row().classes("w-full items-end gap-3"):
                scenario_select = ui.select(label="Saved Scenarios", options={}).classes("min-w-[320px]")
                scenario_name = ui.input("Save Scenario Name", value="scenario_plan").classes("min-w-[220px]")
                ui.space()
                refresh_scenarios_button = ui.button("Refresh").props("flat")
                load_scenario_button = ui.button("Load Scenario").props("color=primary")
                save_scenario_button = ui.button("Save Scenario").props("color=secondary")

        scenario_card = ui.card().classes("w-full")
        scenario_card.props("id=step-scenario")
        with scenario_card:
            ui.label("Step 2 - Scenario Panel").classes("text-lg font-semibold")
            with ui.row().classes("w-full gap-3 items-end"):
                name_template_input = ui.input(label="Scenario Name Template", value=DEFAULT_NAME_TEMPLATE).classes(
                    "min-w-[320px]"
                )
                ui.label("Supported tokens: {index}, {index03}").classes("text-xs text-slate-500")
            template_error = ui.label("").classes("text-sm text-red-600")
            draft_error_label = ui.label("").classes("text-sm text-red-600")
            combo_label = ui.label("1 scenario").classes("text-sm text-slate-500")
            combo_warning = ui.label("").classes("text-sm text-orange-600")
            rows_container = ui.column().classes("w-full gap-3")

        preview_card = ui.card().classes("w-full")
        preview_card.props("id=step-preview")
        with preview_card:
            ui.label("Step 3 - Preview").classes("text-lg font-semibold")
            stale_label = ui.label("").classes("text-sm text-orange-600")
            preview_table = ui.table(
                columns=[
                    {"name": "scenario_id", "label": "Scenario ID", "field": "scenario_id"},
                    {"name": "scenario_name", "label": "Scenario Name", "field": "scenario_name"},
                    {"name": "key_params", "label": "Key Params", "field": "key_params"},
                ],
                rows=[],
                row_key="scenario_id",
                pagination=20,
            ).classes("w-full")

        run_card = ui.card().classes("w-full")
        run_card.props("id=step-run")
        with run_card:
            ui.label("Step 4 - Run").classes("text-lg font-semibold")
            ui.label(
                "Diagnostic runs allow unresolved gaps with warnings. Acceptance requires complete history "
                "and enables warm-up automatically. Neither mode unlocks ranking."
            ).classes("text-sm text-slate-500")
            check_button = ui.button("Check Data Quality", icon="rule").props("outline no-caps")
            check_area = ui.column().classes("w-full gap-2")
            with ui.row().classes("w-full gap-3"):
                preview_button = ui.button("Preview Scenarios", icon="grid_view").props("color=secondary")
                run_button = ui.button("Run", icon="rocket_launch").props("color=primary")
            ui.separator()
            ui.label("Sweep History").classes("text-base font-semibold")
            history_container = ui.column().classes("w-full")

    check_revision = 0

    def _invalidate_check() -> None:
        nonlocal check_revision
        check_revision += 1
        check_area.clear()

    def _set_generated_batch(batch: GeneratedSweepBatch | None) -> None:
        page_state["generated_batch"] = batch
        if batch is None:
            _invalidate_check()
            stale_label.text = ""
            return
        if batch.is_stale:
            stale_label.text = "Preview stale. Run will regenerate from current selections."
        else:
            stale_label.text = ""

    def _mark_generated_stale() -> None:
        batch = page_state.get("generated_batch")
        if isinstance(batch, GeneratedSweepBatch):
            batch.is_stale = True
            _set_generated_batch(batch)

    def _current_draft_key() -> str:
        fp = str(page_state.get("base_config_fingerprint") or "")
        return scenario_draft_key(fp)

    def _serialize_scenario_payload() -> dict[str, Any]:
        base_config = page_state.get("base_config")
        if not isinstance(base_config, RunConfig):
            raise ValueError("Base config is missing")
        return {
            "schema_version": "3.0.0",
            "name_template": str(name_template_input.value or DEFAULT_NAME_TEMPLATE),
            "base_config": base_config.model_dump(mode="json"),
            "rows": serialize_row_states(page_state.get("row_states", {})),
            "single_values": dict(page_state.get("single_values", {})),
            "base_source_mode": str(page_state.get("base_source_mode") or "current"),
            "base_source_ref": page_state.get("base_source_ref"),
        }

    def _persist_draft() -> None:
        try:
            payload = _serialize_scenario_payload()
        except Exception:
            return
        state.db.save_sweep_draft(_current_draft_key(), payload)

    def _restore_state_from_payload(payload: dict[str, Any]) -> bool:
        try:
            replacement = validated_scenario(payload)
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            ui.notify(f"Load failed. Active settings unchanged. {exc}", type="negative")
            return False
        page_state.update(replacement)
        state.set_current_config(replacement["base_config"])
        source_mode_select.value = replacement["base_source_mode"]
        _update_source_controls_visibility()
        name_template_input.value = payload["name_template"]
        name_template_input.update()
        _set_generated_batch(None)
        preview_table.rows = []
        preview_table.update()
        _render_rows()
        _refresh_combo_hint()
        return True

    def _restore_draft() -> None:
        draft = state.db.load_sweep_draft(_current_draft_key())
        if draft is None:
            ui.notify("No draft for this configuration", type="warning")
        elif _restore_state_from_payload(draft):
            base_status.text = "Restored draft"

    def _refresh_combo_hint() -> None:
        row_states = page_state.get("row_states", {})
        if not isinstance(row_states, dict) or not row_states:
            combo_label.text = "1 scenario"
            combo_warning.text = ""
            draft_error_label.text = ""
            return

        base_config = page_state.get("base_config")
        if not isinstance(base_config, RunConfig):
            combo_label.text = "1 scenario"
            combo_warning.text = ""
            draft_error_label.text = ""
            return

        grid_values, errors, sweep_lengths, lock_count = build_grid_values(row_states)
        guard_errors = guard_errors_for_rows(base_config=base_config, row_states=row_states)
        all_errors = list(errors) + guard_errors

        if all_errors:
            draft_error_label.text = " ; ".join(all_errors[:3])
        else:
            draft_error_label.text = ""

        count = scenario_count(grid_values)
        combo_label.text = scenario_count_expression(sweep_lengths, lock_count, count)
        if count > MAX_COMBOS:
            combo_warning.text = f"Exceeds maximum of {MAX_COMBOS} scenarios."
        elif count > WARN_COMBOS:
            combo_warning.text = f"Warning: {count} scenarios may take a long time."
        else:
            combo_warning.text = ""

    def _on_state_changed(*, rerender_rows: bool = False) -> None:
        _invalidate_check()
        _mark_generated_stale()
        _persist_draft()
        _refresh_combo_hint()
        if rerender_rows:
            _render_rows()

    def _single_value_input_text(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, list):
            return ", ".join(str(item) for item in value)
        return str(value)

    def _render_single_field_control(spec: ScenarioFieldSpec, base_dict: dict[str, Any]) -> None:
        single_values = page_state.get("single_values")
        if not isinstance(single_values, dict):
            return
        current = single_values.get(spec.path, get_nested(base_dict, spec.path))

        def _set_single_value(raw_value: Any) -> None:
            try:
                parsed = coerce_param_value(spec, raw_value, allowed_values=spec.allowed_values)
            except Exception as exc:
                ui.notify(str(exc), type="warning")
                return
            single_values[spec.path] = parsed
            _on_state_changed(rerender_rows=False)

        if spec.kind == "bool":
            ui.switch(value=bool(current), on_change=lambda e: _set_single_value(bool(e.value))).props("dense")
            return

        if spec.kind == "enum" and spec.allowed_values:
            options, decode_map = option_tokens_map(spec.allowed_values)
            token = encode_option_value(current)

            def _on_enum_change(e: events.ValueChangeEventArguments) -> None:
                selected_token = str(e.value or "")
                selected = decode_map.get(selected_token, decode_option_value(selected_token))
                _set_single_value(selected)

            ui.select(options=options, value=token, on_change=_on_enum_change).classes("min-w-[260px]")
            return

        ui.input(
            value=_single_value_input_text(current),
            on_change=lambda e: _set_single_value(e.value),
        ).classes("min-w-[260px]")

    def _render_rows() -> None:
        rows_container.clear()
        base_config = page_state.get("base_config")
        row_states = page_state.get("row_states")
        if not isinstance(base_config, RunConfig) or not isinstance(row_states, dict):
            with rows_container:
                ui.label("Load a base config first.").classes("text-slate-500")
            return

        base_dict = base_config.model_dump(mode="json")

        for section in SECTION_ORDER:
            specs = [spec for spec in SCENARIO_FIELD_SPECS if spec.section == section]
            with rows_container, ui.card().classes("w-full"):
                ui.label(section).classes("text-base font-semibold")
                for spec in specs:
                    with ui.row().classes("w-full items-start gap-3"):
                        with ui.column().classes("min-w-[320px]"):
                            ui.label(spec.label).classes("font-medium")
                            ui.label(spec.path).classes("text-[11px] text-slate-500 leading-tight font-mono")

                        if spec.sweep_enabled:
                            row_state = row_states.get(spec.path)
                            if row_state is None:
                                row_state = SweepRowState(mode="off")
                                row_states[spec.path] = row_state
                            base_value = get_nested(base_dict, spec.path)
                            options = effective_row_options(spec, baseline_value=base_value, row_state=row_state)
                            selected = selected_values_from_row_state(spec, row_state, allowed_values=options)
                            apply_selected_values_to_row_state(spec, row_state, selected, allowed_values=options)
                            mode, mode_label, _count = derive_mode_label_and_count(
                                spec, row_state, allowed_values=options
                            )

                            ui.label(mode_label).classes(
                                "min-w-[120px] mt-1 text-xs font-semibold px-3 py-1 rounded-full "
                                f"{mode_badge_classes(mode)}"
                            )

                            option_tokens, decode_map = option_tokens_map(options)
                            selected_tokens = [encode_option_value(value) for value in selected]

                            def _on_values_change(
                                e: events.ValueChangeEventArguments,
                                __spec: ScenarioFieldSpec = spec,
                                __state: SweepRowState = row_state,
                                __base_value: Any = base_value,
                                __decode_map: dict[str, Any] = decode_map,
                            ) -> None:
                                incoming_tokens = normalize_multi_select_value(e.value)
                                incoming_values: list[Any] = []
                                for token in incoming_tokens:
                                    token_str = str(token)
                                    incoming_values.append(__decode_map.get(token_str, decode_option_value(token_str)))
                                current_options = effective_row_options(
                                    __spec,
                                    baseline_value=__base_value,
                                    row_state=__state,
                                )
                                try:
                                    apply_selected_values_to_row_state(
                                        __spec,
                                        __state,
                                        incoming_values,
                                        allowed_values=current_options,
                                    )
                                except Exception as exc:
                                    ui.notify(str(exc), type="warning")
                                _on_state_changed(rerender_rows=True)

                            selector = (
                                ui.select(
                                    options=option_tokens,
                                    value=selected_tokens,
                                    multiple=True,
                                    label="Values",
                                    on_change=_on_values_change,
                                )
                                .classes("flex-grow min-w-[360px]")
                                .props("dense options-dense use-chips clearable")
                            )
                            if spec.lock_only:
                                selector.disable()
                                selector.tooltip("Fixed in the current reference. This field cannot be swept.")

                            with ui.column().classes("min-w-[280px]"):
                                ui.label(f"Baseline: {format_value(base_value)}").classes("text-xs text-slate-500")
                        else:
                            with ui.column().classes("min-w-[360px]"):
                                _render_single_field_control(spec, base_dict)
                                ui.label(f"Baseline: {format_value(get_nested(base_dict, spec.path))}").classes(
                                    "text-xs text-slate-500"
                                )

                    ui.separator().classes("my-0")

    def _render_history() -> None:
        history_container.clear()
        groups = state.db.list_sweep_groups_stats()
        if not groups:
            with history_container:
                ui.label("No sweeps run yet.").classes("text-slate-500")
            return

        rows = [
            {
                "group_id": row["group_id"],
                "runs": row["run_count"],
                "status": "Complete" if row["ok_count"] == row["run_count"] else "Incomplete",
                "ok": row["ok_count"],
                "error": row["error_count"],
                "skipped": row["skipped_count"],
                "created": str(row["created_at"])[:19].replace("T", " "),
            }
            for row in groups
        ]
        selected_group: dict[str, str | None] = {"value": None}

        with history_container:

            def _on_history_select(e: events.TableSelectionEventArguments) -> None:
                picked = e.selection[0] if e.selection else None
                selected_group["value"] = None if not picked else str(picked.get("group_id") or "") or None

            ui.table(
                columns=[
                    {"name": "group_id", "label": "Sweep Group", "field": "group_id"},
                    {"name": "status", "label": "Status", "field": "status"},
                    {"name": "runs", "label": "Runs", "field": "runs"},
                    {"name": "ok", "label": "OK", "field": "ok"},
                    {"name": "error", "label": "Error", "field": "error"},
                    {"name": "skipped", "label": "Skipped", "field": "skipped"},
                    {"name": "created", "label": "Created", "field": "created"},
                ],
                rows=rows,
                row_key="group_id",
                selection="single",
                pagination=10,
                on_select=_on_history_select,
            ).classes("w-full")

            def _open_compare() -> None:
                group_id = selected_group.get("value")
                if not group_id:
                    ui.notify("Select a sweep group first", type="warning")
                    return
                ui.navigate.to(f"/compare?group_id={group_id}")

            ui.button("Open Selected in Compare", on_click=_open_compare).props("color=primary")

    def _apply_base_config(
        config: RunConfig,
        source_label: str,
        *,
        source_mode: str,
        source_ref: str | None,
    ) -> None:
        page_state["base_config"] = config
        state.set_current_config(config)
        page_state["base_config_fingerprint"] = config_fingerprint(config)
        page_state["row_states"] = default_row_states(config)
        page_state["single_values"] = build_empty_single_values(config)
        page_state["base_source_mode"] = source_mode
        page_state["base_source_ref"] = source_ref

        name_template_input.value = DEFAULT_NAME_TEMPLATE
        base_status.text = f"Loaded base config from: {source_label}"
        _set_generated_batch(None)
        preview_table.rows = []
        preview_table.update()
        _render_rows()
        _refresh_combo_hint()

    def _build_named_scenarios() -> tuple[
        list[tuple[str, dict[str, Any], RunConfig]], dict[str, list[Any]], int, list[str]
    ]:
        base_config = page_state.get("base_config")
        row_states = page_state.get("row_states")
        single_values = page_state.get("single_values")
        if (
            not isinstance(base_config, RunConfig)
            or not isinstance(row_states, dict)
            or not isinstance(single_values, dict)
        ):
            raise RuntimeError("Load a base config first")

        template = str(name_template_input.value or "").strip()
        ok, message = validate_name_template(template)
        if not ok:
            raise RuntimeError(message)

        effective_base = build_effective_config(base_config, row_states, single_values)
        grid_values, errors, sweep_lengths, lock_count = build_grid_values(row_states)
        guard_errors = guard_errors_for_rows(base_config=effective_base, row_states=row_states)
        all_errors = list(errors) + guard_errors
        if all_errors:
            raise RuntimeError(" ; ".join(all_errors[:3]))

        count = scenario_count(grid_values)
        combo_label.text = scenario_count_expression(sweep_lengths, lock_count, count)

        if count > MAX_COMBOS:
            raise RuntimeError(f"Too many scenarios ({count} > {MAX_COMBOS})")

        if count == 1:
            return [(effective_base.run_name, {}, effective_base)], grid_values, count, []

        sweep_cfg = SweepConfig(
            base_config=Path("inline"),
            run_prefix="scenario",
            grid=SweepGridConfig(values=grid_values),
        )
        expanded = expand_sweep(sweep_cfg, effective_base)

        named_expanded: list[tuple[str, dict[str, Any], RunConfig]] = []
        for idx, (_run_name, combo, run_config) in enumerate(expanded, start=1):
            scenario_name = render_name_template(template, idx)
            named_expanded.append((scenario_name, combo, run_config.model_copy(update={"run_name": scenario_name})))

        return named_expanded, grid_values, count, []

    def _confirm_off_rows_then(action_label: str, on_continue: Callable[[], None]) -> None:
        row_states = page_state.get("row_states")
        if not isinstance(row_states, dict):
            on_continue()
            return
        off_rows = collect_off_row_labels(row_states)
        if not off_rows:
            on_continue()
            return

        dialog = ui.dialog()

        def _cancel() -> None:
            dialog.close()

        def _proceed() -> None:
            dialog.close()
            on_continue()

        shown = ", ".join(off_rows[:12])
        if len(off_rows) > 12:
            shown = f"{shown}, +{len(off_rows) - 12} more"

        with dialog, ui.card().classes("min-w-[540px]"):
            ui.label(f"{len(off_rows)} rows are OFF").classes("text-lg font-semibold")
            ui.label(
                f"Before {action_label.lower()}, these rows will use baseline values and will not be swept."
            ).classes("text-sm text-slate-500")
            ui.label(shown).classes("text-sm text-slate-700")
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancel", on_click=_cancel).props("flat")
                ui.button("Continue", on_click=_proceed).props("color=primary")

        dialog.open()

    def _generate_preview(*, confirm_off_rows: bool = True) -> None:
        if confirm_off_rows:
            _confirm_off_rows_then(
                "Preview",
                lambda: _generate_preview(confirm_off_rows=False),
            )
            return

        try:
            named_expanded, grid_values, count, _errors = _build_named_scenarios()
        except (ValueError, RuntimeError) as exc:
            ui.notify(str(exc), type="warning")
            return

        base_config = page_state.get("base_config")
        if not isinstance(base_config, RunConfig):
            return
        base_dict = base_config.model_dump(mode="json")
        preview_rows = build_preview_rows(named_expanded, base_dict, limit=100)
        preview_table.rows = preview_rows
        preview_table.update()

        batch = GeneratedSweepBatch(
            base_config_fingerprint=str(page_state.get("base_config_fingerprint") or ""),
            name_template=str(name_template_input.value or DEFAULT_NAME_TEMPLATE),
            grid_values=grid_values,
            expanded=named_expanded,
            preview_rows=preview_rows,
            combo_count=count,
            is_stale=False,
        )
        _set_generated_batch(batch)
        _persist_draft()
        ui.notify(f"Prepared {count} scenario{'s' if count != 1 else ''}", type="positive")

    async def _check_and_run(*, launch: bool) -> None:
        _invalidate_check()
        revision = check_revision
        try:
            named_expanded, _grid_values, count, _errors = _build_named_scenarios()
        except (ValueError, RuntimeError) as exc:
            ui.notify(str(exc), type="warning")
            return

        check_button.disable()
        run_button.disable()
        with check_area, ui.row().classes("items-center"):
            ui.spinner()
            ui.label("Checking source files and trading sessions…")
        try:
            groups = await asyncio.to_thread(check_scenarios, named_expanded)
        except Exception as exc:
            check_area.clear()
            ui.notify(f"Data check failed: {exc}", type="negative")
            return
        finally:
            check_button.enable()
            run_button.enable()
        if revision != check_revision:
            ui.notify("Settings changed. Check the current selection again.", type="warning")
            return
        check_area.clear()
        blocked = sum(len(names) for names, check in groups if check["errors"])
        with check_area:
            scenarios = "scenario" if count == 1 else "scenarios"
            checks = "check" if len(groups) == 1 else "checks"
            ui.label(f"{count} {scenarios} · {len(groups)} data {checks} · {blocked} blocked").classes("font-semibold")
            for names, check in groups:
                if count > 1:
                    ui.label(", ".join(names)).classes("text-sm break-all")
                show_check(check)
        if not launch or (count == 1 and blocked):
            return
        if any(check["warnings"] or check["errors"] for _, check in groups):
            ui.notify("Data quality warnings recorded. Blocked scenarios will not reach LEAN.", type="warning")
        if count == 1:
            config = named_expanded[0][2]
            try:
                job_id = backtest_service.start_run(config)
            except Exception as exc:
                ui.notify(f"Failed to start run: {exc}", type="negative")
                return
            ui.notify("Single scenario run started", type="positive")
            ui.navigate.to(f"/results?job_id={job_id}")
            return

        sweep_group_id = uuid4().hex[:12]
        try:
            backtest_service.start_sweep(named_expanded, sweep_group_id)
            ui.notify(f"Sweep started: {count} runs", type="positive")
            _render_history()
        except (ValueError, RuntimeError) as exc:
            ui.notify(str(exc), type="negative")

    def _update_source_controls_visibility() -> None:
        mode = str(source_mode.value or "current")
        page_state["base_source_mode"] = mode
        recent_select.visible = mode == "recent"
        yaml_path_input.visible = mode == "yaml"

    def _load_from_recent() -> None:
        selected = str(recent_select.value or "").strip()
        if not selected:
            ui.notify("Select a recent run config first", type="warning")
            return
        config = _load_run_config_from_run_dir(Path(selected))
        if config is None:
            ui.notify("Failed to load run_config.json from selected run", type="negative")
            return
        _apply_base_config(config, f"recent run: {selected}", source_mode="recent", source_ref=selected)

    def _load_from_yaml_path() -> None:
        raw = str(yaml_path_input.value or "").strip()
        if not raw:
            ui.notify("Provide a YAML path first", type="warning")
            return
        path = Path(raw).expanduser()
        if not path.exists():
            ui.notify(f"YAML file not found: {path}", type="negative")
            return
        try:
            config = load_run_config(path)
        except Exception as exc:
            ui.notify(f"Failed to load YAML: {exc}", type="negative")
            return
        _apply_base_config(config, f"yaml path: {path}", source_mode="yaml", source_ref=str(path))

    def _load_from_current() -> None:
        current = state.get_current_config()
        if not isinstance(current, RunConfig):
            ui.notify("Current session config not available", type="warning")
            return
        _apply_base_config(current, "current session", source_mode="current", source_ref=None)

    def _on_load_source() -> None:
        mode = str(source_mode.value or "current")
        if mode == "recent":
            _load_from_recent()
        elif mode == "yaml":
            _load_from_yaml_path()
        else:
            _load_from_current()

    def _load_official_qm_preset() -> None:
        preset = config_service.build_default_config()
        _apply_base_config(preset, "official QM preset", source_mode="current", source_ref=None)
        ui.notify("Official QM preset loaded", type="positive")

    def _on_name_template_change() -> None:
        ok, message = validate_name_template(str(name_template_input.value or ""))
        template_error.text = "" if ok else message
        _on_state_changed(rerender_rows=False)

    def _refresh_saved_options() -> None:
        items = config_service.list_saved_configs()
        saved_select.options = {str(item["id"]): f"{item['name']} - {item['updated_at'][:19]}" for item in items}
        saved_select.update()

    def _on_load_saved_config() -> None:
        if not saved_select.value:
            ui.notify("Pick a saved config first", type="warning")
            return
        try:
            loaded = config_service.load_saved_config(int(saved_select.value))
        except Exception as exc:
            ui.notify(f"Load failed: {exc}", type="negative")
            return
        save_name.value = loaded.run_name
        _apply_base_config(loaded, "saved config", source_mode="current", source_ref=None)
        ui.notify("Config loaded", type="positive")

    def _on_save_config() -> None:
        name = str(save_name.value or "").strip()
        if not name:
            ui.notify("Save config name is required", type="warning")
            return

        base_config = page_state.get("base_config")
        row_states = page_state.get("row_states")
        single_values = page_state.get("single_values")
        if (
            not isinstance(base_config, RunConfig)
            or not isinstance(row_states, dict)
            or not isinstance(single_values, dict)
        ):
            ui.notify("Base config is not ready", type="warning")
            return

        try:
            candidate = build_effective_config(base_config, row_states, single_values)
        except Exception as exc:
            ui.notify(f"Save failed: {exc}", type="negative")
            return

        try:
            config_service.save_named_config(name, candidate)
        except Exception as exc:
            ui.notify(f"Save failed: {exc}", type="negative")
            return

        _refresh_saved_options()
        ui.notify("Config saved", type="positive")

    def _refresh_saved_scenarios() -> None:
        items = state.db.list_saved_scenarios()
        scenario_select.options = {str(item["id"]): f"{item['name']} - {item['updated_at'][:19]}" for item in items}
        scenario_select.update()

    def _on_save_scenario() -> None:
        name = str(scenario_name.value or "").strip()
        if not name:
            ui.notify("Scenario name is required", type="warning")
            return
        try:
            payload = _serialize_scenario_payload()
            validated_scenario(payload)
            state.db.save_scenario(name, payload)
        except Exception as exc:
            ui.notify(f"Save scenario failed: {exc}", type="negative")
            return
        _refresh_saved_scenarios()
        ui.notify("Scenario saved", type="positive")

    def _on_load_scenario() -> None:
        if not scenario_select.value:
            ui.notify("Pick a saved scenario first", type="warning")
            return
        try:
            payload = state.db.get_scenario_payload(int(scenario_select.value))
        except Exception as exc:
            ui.notify(f"Load scenario failed: {exc}", type="negative")
            return
        if payload is None:
            ui.notify("Saved scenario not found", type="warning")
            return
        if str(payload.get("schema_version") or "") != "3.0.0":
            ui.notify("Saved scenario schema is not supported", type="warning")
            return

        if not _restore_state_from_payload(payload):
            return
        base_status.text = "Loaded saved scenario"
        ui.notify("Scenario loaded", type="positive")

    # Event wiring
    source_mode_select = source_mode
    source_mode_select.on("update:model-value", lambda _e=None: _update_source_controls_visibility())
    load_source_button.on("click", lambda _e=None: _on_load_source())
    qm_preset_button.on("click", lambda _e=None: _load_official_qm_preset())

    refresh_saved_button.on("click", lambda _e=None: _refresh_saved_options())
    load_saved_button.on("click", lambda _e=None: _on_load_saved_config())
    save_button.on("click", lambda _e=None: _on_save_config())

    refresh_scenarios_button.on("click", lambda _e=None: _refresh_saved_scenarios())
    save_scenario_button.on("click", lambda _e=None: _on_save_scenario())
    restore_draft_button.on("click", lambda _e=None: _restore_draft())
    load_scenario_button.on("click", lambda _e=None: _on_load_scenario())

    name_template_input.on("update:model-value", lambda _e=None: _on_name_template_change())
    preview_button.on("click", lambda _e=None: _generate_preview())
    check_button.on("click", lambda: background_tasks.create(_check_and_run(launch=False)))
    run_button.on(
        "click", lambda: _confirm_off_rows_then("Run", lambda: background_tasks.create(_check_and_run(launch=True)))
    )

    # Initial setup
    recent_options = _recent_config_options(backtest_service)
    recent_select.options = recent_options
    recent_select.update()
    _refresh_saved_options()
    _refresh_saved_scenarios()
    _update_source_controls_visibility()
    _render_history()

    _apply_base_config(initial_config, "current session", source_mode="current", source_ref=None)

    if initial_section == "sweep":
        ui.timer(
            0.05,
            lambda: ui.run_javascript(
                "document.getElementById('step-scenario')?.scrollIntoView({behavior:'smooth', block:'start'});"
            ),
            once=True,
        )
