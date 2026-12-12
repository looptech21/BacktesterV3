"""Config editor component (curated form + YAML toggle)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Callable

from nicegui import ui

from backtester.config import RunConfig
from backtester.gui.services.config_service import ConfigService


def _to_int_list(raw: Any) -> list[int]:
    if raw is None:
        return []
    text = str(raw).strip()
    if not text:
        return []
    values: list[int] = []
    for token in text.replace(";", ",").split(","):
        t = token.strip()
        if not t:
            continue
        values.append(int(t))
    return values


def _to_str_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    text = str(raw).strip()
    if not text:
        return []
    return [part.strip().upper() for part in text.replace("\n", ",").split(",") if part.strip()]


def _to_optional_float(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "":
        return None
    return float(text)


def _to_optional_int(raw: Any) -> int | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "":
        return None
    return int(text)


class ConfigForm:
    """Interactive RunConfig editor with form/YAML modes."""

    def __init__(
        self,
        *,
        config_service: ConfigService,
        initial_config: RunConfig,
        on_change: Callable[[RunConfig], None] | None = None,
        show_yaml_toggle: bool = True,
        show_run_setup_meta: bool = True,
    ) -> None:
        self.config_service = config_service
        self.config = initial_config
        self.on_change = on_change
        self.show_yaml_toggle = bool(show_yaml_toggle)
        self.show_run_setup_meta = bool(show_run_setup_meta)
        self.controls: dict[str, Any] = {}
        self._error_label = None
        self._mode_toggle = None
        self._yaml_editor = None
        self._form_container = None
        self._yaml_container = None
        self._period_hint_label = None

        self.root = ui.column().classes("w-full gap-3")
        with self.root:
            self._mode_toggle = ui.toggle(
                options={"form": "Form", "yaml": "YAML"},
                value="form",
                on_change=lambda _: self._on_mode_changed(),
            ).props("unelevated color=primary")
            self._error_label = ui.label("").classes("text-negative text-sm")
            self._form_container = ui.column().classes("w-full gap-3")
            self._yaml_container = ui.column().classes("w-full gap-2")
            with self._yaml_container:
                self._yaml_editor = ui.textarea(
                    label="RunConfig YAML",
                    value=self.config_service.config_to_yaml(self.config),
                ).props("autogrow").classes("w-full font-mono")
                with ui.row().classes("gap-2"):
                    ui.button("Apply YAML", on_click=self._apply_yaml).props("color=primary")
                    ui.button("Revert YAML", on_click=self._reset_yaml).props("flat")

            if not self.show_yaml_toggle:
                if self._mode_toggle is not None:
                    self._mode_toggle.visible = False
                if self._yaml_container is not None:
                    self._yaml_container.visible = False

        self._render_form_fields()
        self._set_mode("form")

    def get_config(self) -> RunConfig:
        return self.config

    def set_config(self, config: RunConfig) -> None:
        self.config = config
        self._render_form_fields()
        if self._yaml_editor:
            self._yaml_editor.value = self.config_service.config_to_yaml(config)
        self._set_error("")
        if self.on_change is not None:
            self.on_change(config)

    # ------------------------------------------------------------------
    # Internal rendering helpers
    # ------------------------------------------------------------------

    def _render_form_fields(self) -> None:
        if self._form_container is None:
            return
        self.controls.clear()
        self._form_container.clear()
        cfg = self.config

        with self._form_container:
            run_setup_card = ui.card().classes("w-full")
            with run_setup_card:
                ui.label("Run Setup").classes("text-lg font-semibold")
                with ui.grid(columns=2).classes("w-full gap-3"):
                    self.controls["run_name"] = ui.input(
                        "Run Name",
                        value=cfg.run_name,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["output_dir"] = ui.input(
                        "Output Directory",
                        value=str(cfg.output.dir),
                        on_change=lambda _: self._apply_form(),
                    )
            run_setup_card.visible = self.show_run_setup_meta

            with ui.card().classes("w-full"):
                ui.label("Period").classes("text-lg font-semibold")
                month_options = self._available_month_options_for_root(
                    str(cfg.data.parquet_root),
                    cfg.period.start_date,
                    cfg.period.end_date,
                )
                default_start_month = cfg.period.start_date.strftime("%Y-%m")
                default_end_month = cfg.period.end_date.strftime("%Y-%m")
                start_month, end_month = self._coerce_month_pair(month_options, default_start_month, default_end_month)
                with ui.grid(columns=2).classes("w-full gap-3"):
                    self.controls["period.start_month"] = ui.select(
                        label="Start Month",
                        options=month_options,
                        value=start_month,
                        on_change=lambda _: self._on_period_month_changed(),
                    )
                    self.controls["period.end_month"] = ui.select(
                        label="End Month",
                        options=month_options,
                        value=end_month,
                        on_change=lambda _: self._on_period_month_changed(),
                    )

            with ui.card().classes("w-full"):
                ui.label("Data").classes("text-lg font-semibold")
                root_options = self.config_service.parquet_root_options()
                current_root = str(cfg.data.parquet_root)
                if current_root not in root_options:
                    root_options[current_root] = current_root
                with ui.grid(columns=2).classes("w-full gap-3"):
                    self.controls["data.parquet_root_choice"] = ui.select(
                        label="Prepared Data Root",
                        options=root_options,
                        value=current_root,
                        on_change=lambda _: self._on_parquet_root_choice_changed(),
                    ).classes("col-span-2")
                    with ui.row().classes("col-span-2 gap-2 items-center"):
                        ui.button("Use Available Period", on_click=lambda: self._detect_period_from_parquet_root()).props(
                            "outline"
                        )
                        self._period_hint_label = ui.label("").classes("text-sm text-slate-500")
                    self.controls["data.parquet_root"] = ui.input(
                        "Parquet Root",
                        value=str(cfg.data.parquet_root),
                        on_change=lambda _: self._on_parquet_root_input_changed(),
                    ).classes("col-span-2")
                    self.controls["data.timezone"] = ui.input(
                        "Timezone",
                        value=cfg.data.timezone,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.rth_start"] = ui.input(
                        "RTH Start",
                        value=cfg.data.rth_start,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.rth_end"] = ui.input(
                        "RTH End",
                        value=cfg.data.rth_end,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.lean_data_root"] = ui.input(
                        "LEAN Data Root",
                        value=str(cfg.data.lean_data_root),
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.cache_root"] = ui.input(
                        "Cache Root",
                        value=str(cfg.data.cache_root),
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.source_layout"] = ui.select(
                        label="Source Layout",
                        options={"symbol_year": "Symbol/Year Parquet"},
                        value=cfg.data.source_layout,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.lean_feed_scope"] = ui.select(
                        label="LEAN Feed Scope",
                        options={
                            "full": "Full Session (pre + RTH + post)",
                            "rth": "RTH Only",
                        },
                        value=cfg.data.lean_feed_scope,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.split_adjustment_mode"] = ui.select(
                        label="Split Adjustment Mode",
                        options={
                            "none": "None (Already Adjusted)",
                            "splits_backward": "Backward Split-Adjusted",
                        },
                        value=cfg.data.split_adjustment_mode,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["data.split_events_file"] = ui.input(
                        "Split Events File",
                        value=str(cfg.data.split_events_file),
                        on_change=lambda _: self._apply_form(),
                    ).classes("col-span-2")
                    self.controls["data.split_adjust_volume"] = ui.switch(
                        "Scale Volume With Splits",
                        value=cfg.data.split_adjust_volume,
                        on_change=lambda _: self._apply_form(),
                    )
                self._set_period_hint_from_root(current_root)

            with ui.card().classes("w-full"):
                ui.label("Universe").classes("text-lg font-semibold")
                with ui.grid(columns=2).classes("w-full gap-3"):
                    self.controls["universe.mode"] = ui.select(
                        label="Mode",
                        options={"custom_list": "Custom List", "all": "All"},
                        value=cfg.universe.mode,
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["universe.tickers_csv"] = ui.input(
                        "Tickers CSV Path (optional)",
                        value=str(cfg.universe.tickers_csv or ""),
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["universe.tickers"] = ui.input(
                        "Tickers (comma separated)",
                        value=", ".join(cfg.universe.tickers),
                        on_change=lambda _: self._apply_form(),
                    ).classes("col-span-2")
                    self.controls["universe.filters.min_price"] = ui.input(
                        "Min Price",
                        value="" if cfg.universe.filters.min_price is None else str(cfg.universe.filters.min_price),
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["universe.filters.max_price"] = ui.input(
                        "Max Price",
                        value="" if cfg.universe.filters.max_price is None else str(cfg.universe.filters.max_price),
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["universe.filters.min_avg_dollar_vol_20"] = ui.input(
                        "Min Avg Dollar Vol 20",
                        value=""
                        if cfg.universe.filters.min_avg_dollar_vol_20 is None
                        else str(cfg.universe.filters.min_avg_dollar_vol_20),
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["universe.filters.min_adr_pct"] = ui.input(
                        "Min ADR % (optional)",
                        value="" if cfg.universe.filters.min_adr_pct is None else str(cfg.universe.filters.min_adr_pct),
                        on_change=lambda _: self._apply_form(),
                    )
                    self.controls["universe.filters.exclude_otc"] = ui.switch(
                        "Exclude OTC",
                        value=cfg.universe.filters.exclude_otc,
                        on_change=lambda _: self._apply_form(),
                    )

            with ui.card().classes("w-full"):
                ui.label("Setups").classes("text-lg font-semibold")
                with ui.expansion("Common Breakout", icon="trending_up").classes("w-full"):
                    with ui.grid(columns=3).classes("w-full gap-3"):
                        cb = cfg.setups.common_breakout
                        self.controls["setups.common_breakout.enabled"] = ui.switch(
                            "Enabled",
                            value=cb.enabled,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.impulse_lookback_days"] = ui.number(
                            "Impulse Lookback Days",
                            value=cb.impulse_lookback_days,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.min_impulse_return_pct"] = ui.number(
                            "Min Impulse Return %",
                            value=cb.min_impulse_return_pct,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.consolidation_min_days"] = ui.number(
                            "Consolidation Min Days",
                            value=cb.consolidation_min_days,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.consolidation_max_days"] = ui.number(
                            "Consolidation Max Days",
                            value=cb.consolidation_max_days,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.max_consolidation_depth_pct"] = ui.number(
                            "Max Consolidation Depth %",
                            value=cb.max_consolidation_depth_pct,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.min_3m_return_pct"] = ui.input(
                            "Min 3-Month Return % (optional)",
                            value="" if cb.min_3m_return_pct is None else str(cb.min_3m_return_pct),
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.require_orderly_lows"] = ui.switch(
                            "Require Orderly Lows",
                            value=cb.require_orderly_lows,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.consolidation_low_tolerance_pct"] = ui.number(
                            "Consolidation Low Tolerance %",
                            value=cb.consolidation_low_tolerance_pct,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.require_tightening"] = ui.switch(
                            "Require Tightening",
                            value=cb.require_tightening,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.require_ma_alignment"] = ui.switch(
                            "Require MA Alignment",
                            value=cb.require_ma_alignment,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.ma_alignment_periods"] = ui.input(
                            "MA Alignment Periods",
                            value=", ".join(str(v) for v in cb.ma_alignment_periods),
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.ma_alignment_tolerance_pct"] = ui.number(
                            "MA Alignment Tolerance %",
                            value=cb.ma_alignment_tolerance_pct,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.require_volume_contraction"] = ui.switch(
                            "Require Volume Contraction",
                            value=cb.require_volume_contraction,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.max_consolidation_volume_ratio"] = ui.number(
                            "Max Consolidation Volume Ratio",
                            value=cb.max_consolidation_volume_ratio,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.orh_window_minutes"] = ui.number(
                            "ORH Window Minutes",
                            value=cb.orh_window_minutes,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.entry_ladder_minutes"] = ui.input(
                            "Entry Ladder Minutes",
                            value=", ".join(str(v) for v in cb.entry_ladder_minutes),
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.stop_mode"] = ui.select(
                            label="Stop Mode",
                            options=[
                                "running_lod",
                                "running_lod_at_entry",
                                "dminus1_open",
                                "dminus1_low",
                            ],
                            value=cb.stop_mode,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.max_stop_multiple"] = ui.number(
                            "Max Stop Multiple",
                            value=cb.max_stop_multiple,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.partial_exit_day"] = ui.number(
                            "Partial Exit Day",
                            value=cb.partial_exit_day,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.partial_exit_fraction"] = ui.number(
                            "Partial Exit Fraction",
                            value=cb.partial_exit_fraction,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.move_stop_to_be_after_partial"] = ui.switch(
                            "Move Stop to BE After Partial",
                            value=cb.move_stop_to_be_after_partial,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.common_breakout.trailing_ma_days"] = ui.number(
                            "Trailing MA Days",
                            value=cb.trailing_ma_days,
                            on_change=lambda _: self._apply_form(),
                        )

                with ui.expansion("Episodic Pivot", icon="bolt").classes("w-full"):
                    with ui.grid(columns=3).classes("w-full gap-3"):
                        ep = cfg.setups.episodic_pivot
                        self.controls["setups.episodic_pivot.enabled"] = ui.switch(
                            "Enabled",
                            value=ep.enabled,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.min_gap_pct"] = ui.number(
                            "Min Gap %",
                            value=ep.min_gap_pct,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.min_opening_volume_ratio"] = ui.number(
                            "Min Opening Volume Ratio",
                            value=ep.min_opening_volume_ratio,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.opening_volume_window_minutes"] = ui.number(
                            "Opening Volume Window Minutes",
                            value=ep.opening_volume_window_minutes,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.max_prior_runup_pct"] = ui.input(
                            "Max Prior Runup % (optional)",
                            value="" if ep.max_prior_runup_pct is None else str(ep.max_prior_runup_pct),
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.orh_window_minutes"] = ui.number(
                            "ORH Window Minutes",
                            value=ep.orh_window_minutes,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.entry_ladder_minutes"] = ui.input(
                            "Entry Ladder Minutes",
                            value=", ".join(str(v) for v in ep.entry_ladder_minutes),
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.stop_mode"] = ui.select(
                            label="Stop Mode",
                            options=[
                                "running_lod",
                                "running_lod_at_entry",
                                "dminus1_open",
                                "dminus1_low",
                            ],
                            value=ep.stop_mode,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.max_stop_multiple"] = ui.number(
                            "Max Stop Multiple",
                            value=ep.max_stop_multiple,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.max_stop_multiple_hard"] = ui.number(
                            "Max Stop Multiple Hard",
                            value=ep.max_stop_multiple_hard,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.trailing_ma_days"] = ui.number(
                            "Trailing MA Days",
                            value=ep.trailing_ma_days,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.allow_scale_in"] = ui.switch(
                            "Allow Scale In",
                            value=ep.allow_scale_in,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["setups.episodic_pivot.premarket_gate_source_mode"] = ui.select(
                            label="Premarket Gate Source",
                            options={
                                "precomputed_preferred": "Precomputed Preferred",
                                "require_precomputed": "Require Precomputed",
                                "proxy_only": "Proxy Only",
                            },
                            value=ep.premarket_gate_source_mode,
                            on_change=lambda _: self._apply_form(),
                        )

            with ui.expansion("Advanced: Execution", icon="settings").classes("w-full"):
                with ui.card().classes("w-full"):
                    ex = cfg.execution
                    with ui.grid(columns=3).classes("w-full gap-3"):
                        self.controls["execution.initial_cash"] = ui.number(
                            "Initial Cash", value=ex.initial_cash, on_change=lambda _: self._apply_form()
                        )
                        self.controls["execution.max_positions"] = ui.number(
                            "Max Positions", value=ex.max_positions, on_change=lambda _: self._apply_form()
                        )
                        self.controls["execution.risk_per_trade"] = ui.number(
                            "Risk per Trade", value=ex.risk_per_trade, on_change=lambda _: self._apply_form()
                        )
                        self.controls["execution.commission_per_share"] = ui.number(
                            "Commission per Share",
                            value=ex.commission_per_share,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.min_commission"] = ui.number(
                            "Min Commission", value=ex.min_commission, on_change=lambda _: self._apply_form()
                        )
                        self.controls["execution.slippage_bps"] = ui.number(
                            "Slippage (bps)", value=ex.slippage_bps, on_change=lambda _: self._apply_form()
                        )
                        self.controls["execution.entry_margin_buffer_pct"] = ui.number(
                            "Entry Margin Buffer %",
                            value=ex.entry_margin_buffer_pct,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.max_order_error_rate"] = ui.number(
                            "Max Order Error Rate",
                            value=ex.max_order_error_rate,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.max_holding_days"] = ui.input(
                            "Max Holding Days (optional)",
                            value="" if ex.max_holding_days is None else str(ex.max_holding_days),
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.long_only"] = ui.switch(
                            "Long Only",
                            value=ex.long_only,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.allow_overnight"] = ui.switch(
                            "Allow Overnight",
                            value=ex.allow_overnight,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.order_session_scope"] = ui.select(
                            label="Order Session Scope",
                            options={
                                "rth_only": "RTH Only (Execution)",
                                "full": "Full Session (Execution)",
                            },
                            value=ex.order_session_scope,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.exit_session_scope"] = ui.select(
                            label="Exit Session Scope",
                            options={
                                "rth_only": "RTH Only (Exits)",
                                "full": "Full Session (Exits)",
                            },
                            value=ex.exit_session_scope,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["execution.force_flatten_on_end"] = ui.switch(
                            "Force Flatten on End",
                            value=ex.force_flatten_on_end,
                            on_change=lambda _: self._apply_form(),
                        )

            with ui.expansion("Infrastructure: Runner", icon="dns").classes("w-full"):
                with ui.card().classes("w-full"):
                    runner = cfg.runner
                    with ui.grid(columns=2).classes("w-full gap-3"):
                        self.controls["runner.mode"] = ui.select(
                            label="Runner Mode",
                            options=["auto", "docker", "dotnet"],
                            value=runner.mode,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["runner.docker_image"] = ui.input(
                            "Docker Image",
                            value=runner.docker_image,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["runner.algorithm_file"] = ui.input(
                            "Algorithm File",
                            value=runner.algorithm_file,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["runner.lean_repo_path"] = ui.input(
                            "LEAN Repo Path (optional)",
                            value="" if runner.lean_repo_path is None else str(runner.lean_repo_path),
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["runner.auto_convert_data"] = ui.switch(
                            "Auto Convert Data",
                            value=runner.auto_convert_data,
                            on_change=lambda _: self._apply_form(),
                        )
                        self.controls["runner.validate_lean_data"] = ui.switch(
                            "Validate LEAN Data",
                            value=runner.validate_lean_data,
                            on_change=lambda _: self._apply_form(),
                        )

    def _set_mode(self, mode: str) -> None:
        if self._form_container is None or self._yaml_container is None:
            return
        self._form_container.visible = mode == "form"
        self._yaml_container.visible = mode == "yaml"

    def _on_mode_changed(self) -> None:
        if self._mode_toggle is None:
            return
        mode = str(self._mode_toggle.value)
        if mode == "yaml" and self._yaml_editor is not None:
            self._yaml_editor.value = self.config_service.config_to_yaml(self.config)
        self._set_mode(mode)

    def _set_error(self, message: str) -> None:
        if self._error_label is not None:
            self._error_label.text = message

    def _available_month_options_for_root(self, root_value: str, fallback_start: date, fallback_end: date) -> list[str]:
        options = self.config_service.available_months_for_parquet_root(Path(root_value))
        if options:
            return options
        detected = self.config_service.detect_period_for_parquet_root(Path(root_value))
        if detected is not None:
            return self.config_service.expand_month_range(detected[0], detected[1])
        fallback = self.config_service.expand_month_range(fallback_start, fallback_end)
        if fallback:
            return fallback
        return [fallback_start.strftime("%Y-%m")]

    @staticmethod
    def _coerce_month_pair(month_options: list[str], start_month: str, end_month: str) -> tuple[str, str]:
        if not month_options:
            return start_month, end_month
        start_value = start_month if start_month in month_options else month_options[0]
        end_value = end_month if end_month in month_options else month_options[-1]
        if month_options.index(start_value) > month_options.index(end_value):
            end_value = start_value
        return start_value, end_value

    def _sync_month_controls(self, root_value: str, *, set_full_range: bool) -> bool:
        start_control = self.controls.get("period.start_month")
        end_control = self.controls.get("period.end_month")
        if start_control is None or end_control is None:
            return False

        fallback_start = self.config.period.start_date
        fallback_end = self.config.period.end_date
        month_options = self._available_month_options_for_root(root_value, fallback_start, fallback_end)
        if not month_options:
            return False

        start_control.options = month_options
        end_control.options = month_options

        if set_full_range:
            start_value = month_options[0]
            end_value = month_options[-1]
        else:
            start_value = str(start_control.value or "").strip()
            end_value = str(end_control.value or "").strip()

        start_value, end_value = self._coerce_month_pair(month_options, start_value, end_value)
        start_control.value = start_value
        end_control.value = end_value
        start_control.update()
        end_control.update()
        return True

    def _on_period_month_changed(self) -> None:
        root_control = self.controls.get("data.parquet_root")
        root_text = str(root_control.value).strip() if root_control is not None else ""
        if root_text:
            self._sync_month_controls(root_text, set_full_range=False)
        self._apply_form()

    def _set_period_hint_from_root(self, root_value: str) -> None:
        if self._period_hint_label is None:
            return
        detected = self.config_service.detect_period_for_parquet_root(Path(root_value))
        if detected is None:
            self._period_hint_label.text = "Detected available period: not found"
            return
        start_day, end_day = detected
        timeframe_label = ""
        timeframe: str | None = None
        parts = list(Path(root_value).parts)
        for idx, part in enumerate(parts):
            if part == "bars" and idx + 1 < len(parts):
                candidate = parts[idx + 1]
                if candidate in {"1m", "5m", "15m", "1h", "1d"}:
                    timeframe = candidate
                    break

        if timeframe and timeframe != "1m":
            timeframe_label = f" (timeframe={timeframe}; coarser bars reduce execution fidelity)"

        self._period_hint_label.text = f"Detected available period: {start_day} to {end_day}{timeframe_label}"

    def _on_parquet_root_choice_changed(self) -> None:
        selected = str(self.controls["data.parquet_root_choice"].value or "").strip()
        if not selected:
            return
        self.controls["data.parquet_root"].value = selected
        recommended_lean_root = self.config_service.lean_data_root_for_parquet_root(Path(selected))
        self.controls["data.lean_data_root"].value = str(recommended_lean_root)
        self._detect_period_from_parquet_root(notify=False)

    def _on_parquet_root_input_changed(self) -> None:
        root_text = str(self.controls["data.parquet_root"].value or "").strip()
        if root_text:
            choice_control = self.controls.get("data.parquet_root_choice")
            if choice_control is not None and root_text in choice_control.options:
                choice_control.value = root_text
                choice_control.update()
        self._set_period_hint_from_root(root_text)
        self._apply_form()

    def _detect_period_from_parquet_root(self, notify: bool = True) -> None:
        root_text = str(self.controls["data.parquet_root"].value or "").strip()
        if not root_text:
            if notify:
                ui.notify("Parquet Root is empty", type="warning")
            return
        if not self._sync_month_controls(root_text, set_full_range=True):
            self._set_period_hint_from_root(root_text)
            if notify:
                ui.notify("Could not detect period from selected data root", type="warning")
            return

        start_month = str(self.controls["period.start_month"].value or "")
        end_month = str(self.controls["period.end_month"].value or "")
        self._set_period_hint_from_root(root_text)
        self._apply_form()
        if notify:
            ui.notify(f"Applied detected period months: {start_month} to {end_month}", type="positive")

    def _reset_yaml(self) -> None:
        if self._yaml_editor is not None:
            self._yaml_editor.value = self.config_service.config_to_yaml(self.config)
        self._set_error("")

    def _apply_yaml(self) -> None:
        if self._yaml_editor is None:
            return
        try:
            config = self.config_service.yaml_to_config(self._yaml_editor.value)
        except Exception as exc:
            self._set_error(f"YAML validation failed: {exc}")
            return
        self.set_config(config)
        self._set_error("")
        ui.notify("YAML applied", type="positive")

    def _apply_form(self) -> None:
        try:
            candidate = self._build_candidate_dict()
            config = RunConfig.model_validate(candidate)
        except Exception as exc:
            self._set_error(f"Form validation failed: {exc}")
            return

        self.config = config
        if self._yaml_editor is not None:
            self._yaml_editor.value = self.config_service.config_to_yaml(config)
        self._set_error("")
        if self.on_change is not None:
            self.on_change(config)

    def _build_candidate_dict(self) -> dict[str, Any]:
        data = self.config.model_dump(mode="json")
        controls = self.controls

        data["run_name"] = str(controls["run_name"].value).strip() or "backtest_run"
        data["output"]["dir"] = str(controls["output_dir"].value).strip()

        start_month = str(controls["period.start_month"].value or "").strip()
        end_month = str(controls["period.end_month"].value or "").strip()
        start_day, _ = self.config_service.month_start_end(start_month)
        _, end_day = self.config_service.month_start_end(end_month)
        data["period"]["start_date"] = start_day
        data["period"]["end_date"] = end_day

        data["data"]["parquet_root"] = str(controls["data.parquet_root"].value).strip()
        data["data"]["timezone"] = str(controls["data.timezone"].value).strip()
        data["data"]["source_layout"] = str(controls["data.source_layout"].value or "symbol_year")
        data["data"]["lean_feed_scope"] = str(controls["data.lean_feed_scope"].value or "full")
        data["data"]["rth_start"] = str(controls["data.rth_start"].value).strip()
        data["data"]["rth_end"] = str(controls["data.rth_end"].value).strip()
        data["data"]["lean_data_root"] = str(controls["data.lean_data_root"].value).strip()
        data["data"]["cache_root"] = str(controls["data.cache_root"].value).strip()
        data["data"]["split_adjustment_mode"] = str(controls["data.split_adjustment_mode"].value or "none")
        data["data"]["split_events_file"] = str(controls["data.split_events_file"].value).strip()
        data["data"]["split_adjust_volume"] = bool(controls["data.split_adjust_volume"].value)

        data["universe"]["mode"] = str(controls["universe.mode"].value)
        tickers_csv = str(controls["universe.tickers_csv"].value).strip()
        data["universe"]["tickers_csv"] = tickers_csv if tickers_csv else None
        data["universe"]["tickers"] = _to_str_list(controls["universe.tickers"].value)
        data["universe"]["filters"]["min_price"] = _to_optional_float(controls["universe.filters.min_price"].value)
        data["universe"]["filters"]["max_price"] = _to_optional_float(controls["universe.filters.max_price"].value)
        data["universe"]["filters"]["min_avg_dollar_vol_20"] = _to_optional_float(
            controls["universe.filters.min_avg_dollar_vol_20"].value
        )
        data["universe"]["filters"]["min_adr_pct"] = _to_optional_float(
            controls["universe.filters.min_adr_pct"].value
        )
        data["universe"]["filters"]["exclude_otc"] = bool(controls["universe.filters.exclude_otc"].value)

        data["setups"]["common_breakout"]["enabled"] = bool(controls["setups.common_breakout.enabled"].value)
        data["setups"]["common_breakout"]["impulse_lookback_days"] = int(
            controls["setups.common_breakout.impulse_lookback_days"].value
        )
        data["setups"]["common_breakout"]["min_impulse_return_pct"] = float(
            controls["setups.common_breakout.min_impulse_return_pct"].value
        )
        data["setups"]["common_breakout"]["consolidation_min_days"] = int(
            controls["setups.common_breakout.consolidation_min_days"].value
        )
        data["setups"]["common_breakout"]["consolidation_max_days"] = int(
            controls["setups.common_breakout.consolidation_max_days"].value
        )
        data["setups"]["common_breakout"]["max_consolidation_depth_pct"] = float(
            controls["setups.common_breakout.max_consolidation_depth_pct"].value
        )
        data["setups"]["common_breakout"]["min_3m_return_pct"] = _to_optional_float(
            controls["setups.common_breakout.min_3m_return_pct"].value
        )
        data["setups"]["common_breakout"]["require_orderly_lows"] = bool(
            controls["setups.common_breakout.require_orderly_lows"].value
        )
        data["setups"]["common_breakout"]["consolidation_low_tolerance_pct"] = float(
            controls["setups.common_breakout.consolidation_low_tolerance_pct"].value
        )
        data["setups"]["common_breakout"]["require_tightening"] = bool(
            controls["setups.common_breakout.require_tightening"].value
        )
        data["setups"]["common_breakout"]["require_ma_alignment"] = bool(
            controls["setups.common_breakout.require_ma_alignment"].value
        )
        data["setups"]["common_breakout"]["ma_alignment_periods"] = _to_int_list(
            controls["setups.common_breakout.ma_alignment_periods"].value
        )
        data["setups"]["common_breakout"]["ma_alignment_tolerance_pct"] = float(
            controls["setups.common_breakout.ma_alignment_tolerance_pct"].value
        )
        data["setups"]["common_breakout"]["require_volume_contraction"] = bool(
            controls["setups.common_breakout.require_volume_contraction"].value
        )
        data["setups"]["common_breakout"]["max_consolidation_volume_ratio"] = float(
            controls["setups.common_breakout.max_consolidation_volume_ratio"].value
        )
        data["setups"]["common_breakout"]["orh_window_minutes"] = int(
            controls["setups.common_breakout.orh_window_minutes"].value
        )
        data["setups"]["common_breakout"]["entry_ladder_minutes"] = _to_int_list(
            controls["setups.common_breakout.entry_ladder_minutes"].value
        )
        data["setups"]["common_breakout"]["stop_mode"] = str(controls["setups.common_breakout.stop_mode"].value)
        data["setups"]["common_breakout"]["max_stop_multiple"] = float(
            controls["setups.common_breakout.max_stop_multiple"].value
        )
        data["setups"]["common_breakout"]["partial_exit_day"] = int(
            controls["setups.common_breakout.partial_exit_day"].value
        )
        data["setups"]["common_breakout"]["partial_exit_fraction"] = float(
            controls["setups.common_breakout.partial_exit_fraction"].value
        )
        data["setups"]["common_breakout"]["move_stop_to_be_after_partial"] = bool(
            controls["setups.common_breakout.move_stop_to_be_after_partial"].value
        )
        data["setups"]["common_breakout"]["trailing_ma_days"] = int(
            controls["setups.common_breakout.trailing_ma_days"].value
        )

        data["setups"]["episodic_pivot"]["enabled"] = bool(controls["setups.episodic_pivot.enabled"].value)
        data["setups"]["episodic_pivot"]["min_gap_pct"] = float(controls["setups.episodic_pivot.min_gap_pct"].value)
        data["setups"]["episodic_pivot"]["min_opening_volume_ratio"] = float(
            controls["setups.episodic_pivot.min_opening_volume_ratio"].value
        )
        data["setups"]["episodic_pivot"]["opening_volume_window_minutes"] = int(
            controls["setups.episodic_pivot.opening_volume_window_minutes"].value
        )
        data["setups"]["episodic_pivot"]["max_prior_runup_pct"] = _to_optional_float(
            controls["setups.episodic_pivot.max_prior_runup_pct"].value
        )
        data["setups"]["episodic_pivot"]["orh_window_minutes"] = int(
            controls["setups.episodic_pivot.orh_window_minutes"].value
        )
        data["setups"]["episodic_pivot"]["entry_ladder_minutes"] = _to_int_list(
            controls["setups.episodic_pivot.entry_ladder_minutes"].value
        )
        data["setups"]["episodic_pivot"]["stop_mode"] = str(controls["setups.episodic_pivot.stop_mode"].value)
        data["setups"]["episodic_pivot"]["max_stop_multiple"] = float(
            controls["setups.episodic_pivot.max_stop_multiple"].value
        )
        data["setups"]["episodic_pivot"]["max_stop_multiple_hard"] = float(
            controls["setups.episodic_pivot.max_stop_multiple_hard"].value
        )
        data["setups"]["episodic_pivot"]["trailing_ma_days"] = int(
            controls["setups.episodic_pivot.trailing_ma_days"].value
        )
        data["setups"]["episodic_pivot"]["allow_scale_in"] = bool(
            controls["setups.episodic_pivot.allow_scale_in"].value
        )
        data["setups"]["episodic_pivot"]["premarket_gate_source_mode"] = str(
            controls["setups.episodic_pivot.premarket_gate_source_mode"].value or "precomputed_preferred"
        )

        data["execution"]["initial_cash"] = float(controls["execution.initial_cash"].value)
        data["execution"]["max_positions"] = int(controls["execution.max_positions"].value)
        data["execution"]["risk_per_trade"] = float(controls["execution.risk_per_trade"].value)
        data["execution"]["commission_per_share"] = float(controls["execution.commission_per_share"].value)
        data["execution"]["min_commission"] = float(controls["execution.min_commission"].value)
        data["execution"]["slippage_bps"] = float(controls["execution.slippage_bps"].value)
        data["execution"]["entry_margin_buffer_pct"] = float(controls["execution.entry_margin_buffer_pct"].value)
        data["execution"]["max_order_error_rate"] = float(controls["execution.max_order_error_rate"].value)
        data["execution"]["max_holding_days"] = _to_optional_int(controls["execution.max_holding_days"].value)
        data["execution"]["long_only"] = bool(controls["execution.long_only"].value)
        data["execution"]["allow_overnight"] = bool(controls["execution.allow_overnight"].value)
        data["execution"]["order_session_scope"] = str(
            controls["execution.order_session_scope"].value or "rth_only"
        )
        data["execution"]["exit_session_scope"] = str(
            controls["execution.exit_session_scope"].value or "rth_only"
        )
        data["execution"]["force_flatten_on_end"] = bool(controls["execution.force_flatten_on_end"].value)

        data["runner"]["mode"] = str(controls["runner.mode"].value)
        data["runner"]["docker_image"] = str(controls["runner.docker_image"].value).strip()
        data["runner"]["algorithm_file"] = str(controls["runner.algorithm_file"].value).strip()
        lean_repo_path = str(controls["runner.lean_repo_path"].value).strip()
        data["runner"]["lean_repo_path"] = lean_repo_path if lean_repo_path else None
        data["runner"]["auto_convert_data"] = bool(controls["runner.auto_convert_data"].value)
        data["runner"]["validate_lean_data"] = bool(controls["runner.validate_lean_data"].value)

        return data
