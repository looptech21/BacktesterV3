"""Results tab page."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import plotly.graph_objects as go
import yaml
from nicegui import events, ui

from backtester.gui.components.metrics_cards import MetricsCards
from backtester.gui.components.progress import PipelineProgress
from backtester.gui.components.trade_inspection import TradeInspectionPanel
from backtester.gui.services.backtest_service import BacktestService
from backtester.gui.state import AppState


def _query_param(name: str) -> str | None:
    try:
        value = ui.context.client.request.query_params.get(name)
    except Exception:
        value = None
    return value


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _fmt_number(value: Any, precision: int = 2) -> str:
    number = _safe_float(value, 0.0)
    return f"{number:,.{precision}f}"


def _fmt_percent(value: Any, precision: int = 2) -> str:
    number = _safe_float(value, 0.0)
    return f"{number * 100:.{precision}f}%"


def trade_row_id(trade: dict[str, Any], index: int) -> str:
    raw = trade.get("trade_id")
    if raw in (None, ""):
        return f"trade_{index}"
    return str(raw)


def pick_selected_trade_id(trades: list[dict[str, Any]], preferred_trade_id: str | None) -> str | None:
    if not trades:
        return None
    available = {trade_row_id(trade, idx) for idx, trade in enumerate(trades)}
    if preferred_trade_id and preferred_trade_id in available:
        return preferred_trade_id
    return trade_row_id(trades[0], 0)


def get_trade_by_row_id(trades: list[dict[str, Any]], row_id: str | None) -> dict[str, Any] | None:
    if not row_id:
        return None
    for idx, trade in enumerate(trades):
        if trade_row_id(trade, idx) == row_id:
            return trade
    return None


def _prepare_trade_rows(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx, trade in enumerate(trades):
        row = dict(trade)
        row_id = trade_row_id(trade, idx)
        row["_trade_row_id"] = row_id
        if row.get("trade_id") in (None, ""):
            row["trade_id"] = row_id
        row["entry_price"] = _fmt_number(trade.get("entry_price"))
        row["exit_price"] = _fmt_number(trade.get("exit_price"))
        row["pnl_net"] = _fmt_number(trade.get("pnl_net"))
        row["return_pct"] = _fmt_percent(trade.get("return_pct"))
        rows.append(row)
    return rows



def _year_from_day(value: Any) -> str:
    text = str(value or "").strip()
    return text[:4] if len(text) >= 4 else ""


def _normalize_filter_value(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw or raw.upper() == "ALL":
        return "ALL"
    return raw


def _prepare_setup_decision_rows(decisions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx, item in enumerate(decisions):
        if not isinstance(item, dict):
            continue
        row = dict(item)
        row["_decision_row_id"] = str(row.get("candidate_key") or row.get("setup_lot_id") or f"decision_{idx}")
        row["symbol"] = str(row.get("symbol", "")).upper()
        row["setup_type"] = str(row.get("setup_type", ""))
        row["status"] = str(row.get("status", ""))
        row["trade_day"] = str(row.get("trade_day", ""))
        row["scan_day"] = str(row.get("scan_day", ""))
        row["year"] = _year_from_day(row.get("trade_day") or row.get("scan_day"))
        row["entry_stage"] = int(row.get("entry_stage", 0) or 0)
        row["rejection_count"] = int(row.get("rejection_count", 0) or 0)
        row["submission_count"] = int(row.get("submission_count", 0) or 0)
        row["entry_fill_count"] = int(row.get("entry_fill_count", 0) or 0)
        row["final_reason_code"] = str(row.get("final_reason_code", ""))
        row["final_reason_label"] = str(row.get("final_reason_label", ""))
        row["final_reason_group"] = str(row.get("final_reason_group", ""))
        row["final_reason_message"] = str(row.get("final_reason_message", ""))
        if row.get("linked_trade_ids"):
            row["linked_trade_id"] = ", ".join(row["linked_trade_ids"])
        linked_pnl = row.get("linked_trade_pnl_net")
        row["linked_trade_pnl_net"] = "" if linked_pnl in (None, "") else _fmt_number(linked_pnl)
        rows.append(row)

    rows.sort(
        key=lambda r: (
            str(r.get("trade_day", "")),
            str(r.get("symbol", "")),
            str(r.get("setup_type", "")),
            int(r.get("entry_stage", 0)),
        )
    )
    return rows


def _prepare_scanner_rejection_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(rows):
        if not isinstance(item, dict):
            continue
        row = dict(item)
        row["_scanner_row_id"] = f"scanner_{idx}"
        row["symbol"] = str(row.get("symbol", "")).upper()
        row["trade_day"] = str(row.get("trade_day", ""))
        row["scan_day"] = str(row.get("scan_day", ""))
        row["year"] = _year_from_day(row.get("trade_day") or row.get("scan_day"))
        row["reason_code"] = str(row.get("reason_code", ""))
        row["reason_label"] = str(row.get("reason_label", ""))
        row["reason_group"] = str(row.get("reason_group", ""))
        row["message"] = str(row.get("message", ""))
        out.append(row)

    out.sort(key=lambda r: (str(r.get("trade_day", "")), str(r.get("symbol", "")), str(r.get("reason_code", ""))))
    return out


def filter_setup_decision_rows(
    rows: list[dict[str, Any]],
    *,
    symbol: str = "ALL",
    setup_type: str = "ALL",
    status: str = "ALL",
    reason_group: str = "ALL",
    year: str = "ALL",
) -> list[dict[str, Any]]:
    symbol_filter = _normalize_filter_value(symbol).upper()
    setup_filter = _normalize_filter_value(setup_type).lower()
    status_filter = _normalize_filter_value(status).lower()
    reason_filter = _normalize_filter_value(reason_group).lower()
    year_filter = _normalize_filter_value(year)

    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        row_symbol = str(row.get("symbol", "")).upper()
        row_setup = str(row.get("setup_type", "")).lower()
        row_status = str(row.get("status", "")).lower()
        row_reason_group = str(row.get("final_reason_group", "")).lower()
        row_year = str(row.get("year", _year_from_day(row.get("trade_day") or row.get("scan_day"))))

        if symbol_filter != "ALL" and row_symbol != symbol_filter:
            continue
        if setup_filter != "all" and row_setup != setup_filter:
            continue
        if status_filter != "all" and row_status != status_filter:
            continue
        if reason_filter != "all" and row_reason_group != reason_filter:
            continue
        if year_filter != "ALL" and row_year != year_filter:
            continue
        out.append(row)
    return out


def filter_scanner_rejection_rows(
    rows: list[dict[str, Any]],
    *,
    symbol: str = "ALL",
    reason_group: str = "ALL",
    year: str = "ALL",
) -> list[dict[str, Any]]:
    symbol_filter = _normalize_filter_value(symbol).upper()
    reason_filter = _normalize_filter_value(reason_group).lower()
    year_filter = _normalize_filter_value(year)

    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        row_symbol = str(row.get("symbol", "")).upper()
        row_reason_group = str(row.get("reason_group", "")).lower()
        row_year = str(row.get("year", _year_from_day(row.get("trade_day") or row.get("scan_day"))))
        if symbol_filter != "ALL" and row_symbol != symbol_filter:
            continue
        if reason_filter != "all" and row_reason_group != reason_filter:
            continue
        if year_filter != "ALL" and row_year != year_filter:
            continue
        out.append(row)
    return out


def _execution_tables(artifacts: dict[str, Any]) -> None:
    for key, label, fields in (
        ("fills", "Executions", (
            "symbol", "order_id", "order_event_id", "fill_ts_utc", "side", "qty", "fill_price", "fee", "slippage",
        )),
        ("open_lots", "Open lots", (
            "symbol", "entry_order_id", "entry_order_event_id", "entry_price", "remaining_qty", "remaining_entry_fee",
        )),
    ):
        rows = artifacts.get(key)
        if isinstance(rows, list) and rows:
            with ui.expansion(f"{label} ({len(rows)})").classes("w-full"):
                ui.table(
                    columns=[{"name": k, "label": k.replace("_", " ").title(), "field": k} for k in fields],
                    rows=[dict(row, _index=i) for i, row in enumerate(rows)],
                    row_key="_index",
                    pagination=20,
                ).classes("w-full")


def render_results_page(state: AppState, backtest_service: BacktestService) -> None:
    job_id_hint = _query_param("job_id")
    run_id_hint = _query_param("run_id")
    page_state: dict[str, Any] = {"selected_trade_id": None}

    with ui.column().classes("w-full max-w-[1200px] mx-auto gap-4 p-4"):
        ui.label("Results").classes("text-3xl font-bold")
        ui.label("Inspect metrics, equity curve, fills, and pipeline stage outcomes.").classes("text-slate-500")

        run_select = ui.select(label="Run", options={}).classes("min-w-[420px]")
        quality_container = ui.column().classes("w-full")
        metrics_cards = MetricsCards()
        progress = PipelineProgress()
        chart_container = ui.column().classes("w-full")
        trades_container = ui.column().classes("w-full")
        setup_decisions_container = ui.column().classes("w-full")
        inspection_panel = TradeInspectionPanel()
        details_container = ui.column().classes("w-full")

        def refresh_run_options() -> dict[str, str]:
            runs = backtest_service.list_runs(limit=300)
            options = {
                str(item.id): f"#{item.id} {item.run_name} ({item.status})"
                for item in runs
                if item.id is not None
            }
            run_select.options = options
            run_select.update()
            return options

        def render_artifacts(run_id: int) -> None:
            summary = backtest_service.get_run(run_id)
            if summary is None:
                ui.notify(f"Run not found: {run_id}", type="warning")
                return

            state.set_selected_run_id(run_id)
            artifacts = backtest_service.load_run_artifacts(Path(summary.run_dir)) if summary.run_dir else {}
            metrics = dict(artifacts.get("metrics") or summary.metrics or {})
            quality_container.clear()
            quality = metrics.get("quality_status", "unverified")
            with quality_container, ui.card().classes("w-full"):
                ui.label(f"Run {summary.status} · Quality {quality}").classes("text-lg font-semibold")
                if summary.error:
                    ui.label(summary.error).classes("text-red-600")
                for reason in metrics.get("quality_reasons", []):
                    if reason != summary.error:
                        ui.label(reason)
                if quality == "unverified":
                    ui.label("Historical report without verification. Excluded from comparison.")
            trades = artifacts.get("trades", [])
            if not isinstance(trades, list):
                trades = []
            stages = artifacts.get("stages", []) or summary.stages
            run_config = artifacts.get("run_config", {})
            if not isinstance(run_config, dict):
                run_config = {}
            manifest = artifacts.get("manifest", {})

            setup_decisions_raw = artifacts.get("setup_decisions", [])
            if not isinstance(setup_decisions_raw, list):
                setup_decisions_raw = []
            setup_decisions = _prepare_setup_decision_rows(setup_decisions_raw)

            setup_decision_summary = artifacts.get("setup_decision_summary", {})
            if not isinstance(setup_decision_summary, dict):
                setup_decision_summary = {}

            scanner_rejections_raw = artifacts.get("scanner_rejections", [])
            if not isinstance(scanner_rejections_raw, list):
                scanner_rejections_raw = []
            scanner_rejections = _prepare_scanner_rejection_rows(scanner_rejections_raw)

            metrics.setdefault("starting_balance", (run_config.get("execution") or {}).get("initial_cash"))
            metrics_cards.set_metrics(metrics)
            progress.set_from_stages(stages)

            chart_container.clear()
            curve = metrics.get("equity_curve", [])
            dates = metrics.get("equity_dates")
            with chart_container, ui.card().classes("w-full"):
                title = "Daily portfolio equity (USD)" if dates else "Historical cumulative realized PnL"
                if curve and any(v is not None for v in curve):
                    ui.label(title).classes("text-lg font-semibold")
                    fig = go.Figure()
                    fig.add_trace(
                        go.Scatter(
                            x=dates or list(range(1, len(curve) + 1)),
                            y=curve,
                            mode="lines+markers",
                            marker={"size": 3},
                            connectgaps=False,
                            name=title,
                        )
                    )
                    fig.update_layout(height=320, margin=dict(l=20, r=20, t=30, b=20))
                    ui.plotly(fig).classes("w-full")
                else:
                    ui.label("No equity curve data found for this run.")

            trades_container.clear()
            inspection_panel.set_context(run_config, trades)
            with trades_container, ui.card().classes("w-full"):
                _execution_tables(artifacts)
                ui.label(f"Matched lots ({len(trades)})").classes("text-lg font-semibold")
                if trades:
                    rows = _prepare_trade_rows(trades)
                    rows_by_id = {str(row["_trade_row_id"]): row for row in rows}

                    def on_trade_select(e: events.TableSelectionEventArguments) -> None:
                        selected_row = e.selection[0] if e.selection else None
                        selected_id = str((selected_row or {}).get("_trade_row_id") or "").strip() or None
                        page_state["selected_trade_id"] = selected_id
                        inspection_panel.set_active_trade(get_trade_by_row_id(trades, selected_id))

                    table = ui.table(
                        columns=[
                            {"name": "trade_id", "label": "Trade ID", "field": "trade_id"},
                            {"name": "entry_order_id", "label": "Entry order", "field": "entry_order_id"},
                            {"name": "exit_order_id", "label": "Exit order", "field": "exit_order_id"},
                            {"name": "qty", "label": "Shares", "field": "qty"},
                            {"name": "symbol", "label": "Symbol", "field": "symbol"},
                            {"name": "setup_type", "label": "Setup", "field": "setup_type"},
                            {"name": "entry_fill_ts_utc", "label": "Entry TS", "field": "entry_fill_ts_utc"},
                            {"name": "entry_price", "label": "Entry", "field": "entry_price"},
                            {"name": "exit_fill_ts_utc", "label": "Exit TS", "field": "exit_fill_ts_utc"},
                            {"name": "exit_price", "label": "Exit", "field": "exit_price"},
                            {"name": "pnl_net", "label": "PnL Net", "field": "pnl_net"},
                            {"name": "return_pct", "label": "Return", "field": "return_pct"},
                            {"name": "exit_reason", "label": "Exit Reason", "field": "exit_reason"},
                        ],
                        rows=rows,
                        row_key="_trade_row_id",
                        pagination=20,
                        selection="single",
                        on_select=on_trade_select,
                    ).classes("w-full")

                    selected_id = pick_selected_trade_id(trades, page_state.get("selected_trade_id"))
                    page_state["selected_trade_id"] = selected_id
                    if selected_id is not None:
                        selected_trade = get_trade_by_row_id(trades, selected_id)
                        inspection_panel.set_active_trade(selected_trade)
                        selected_row = rows_by_id.get(selected_id)
                        if selected_row is not None:
                            table.selected = [selected_row]
                            table.update()
                else:
                    inspection_panel.set_active_trade(None)
                    ui.label("No trades found.")

            setup_decisions_container.clear()
            with setup_decisions_container, ui.card().classes("w-full"):
                ui.label("Setup Decisions").classes("text-lg font-semibold")
                status_counts = setup_decision_summary.get("status_counts", {})
                total_candidates = int(setup_decision_summary.get("total_candidates", len(setup_decisions)) or 0)
                taken_total = int(status_counts.get("taken", 0))
                rejected_total = int(status_counts.get("rejected", 0))
                submitted_unfilled_total = int(status_counts.get("submitted_unfilled", 0))
                not_triggered_total = int(status_counts.get("not_triggered", 0))
                ui.label(
                    f"Candidates: {total_candidates} | Taken: {taken_total} | Rejected: {rejected_total} | "
                    f"Submitted-Unfilled: {submitted_unfilled_total} | Not Triggered: {not_triggered_total} | "
                    f"Scanner Rejects: {len(scanner_rejections)}"
                ).classes("text-slate-500")

                if setup_decisions or scanner_rejections:
                    symbol_options = ["ALL"] + sorted(
                        {
                            str(row.get("symbol", "")).upper()
                            for row in setup_decisions + scanner_rejections
                            if str(row.get("symbol", "")).strip()
                        }
                    )
                    setup_options = ["ALL"] + sorted(
                        {
                            str(row.get("setup_type", "")).lower()
                            for row in setup_decisions
                            if str(row.get("setup_type", "")).strip()
                        }
                    )
                    status_options = ["ALL", "taken", "rejected", "submitted_unfilled", "not_triggered"]
                    reason_group_options = ["ALL"] + sorted(
                        {
                            str(row.get("final_reason_group", "")).lower()
                            for row in setup_decisions
                            if str(row.get("final_reason_group", "")).strip()
                        }
                        | {
                            str(row.get("reason_group", "")).lower()
                            for row in scanner_rejections
                            if str(row.get("reason_group", "")).strip()
                        }
                    )
                    year_options = ["ALL"] + sorted(
                        {
                            str(row.get("year", ""))
                            for row in setup_decisions + scanner_rejections
                            if str(row.get("year", "")).strip()
                        }
                    )

                    with ui.row().classes("w-full gap-3 items-end"):
                        symbol_filter = ui.select(symbol_options, value="ALL", label="Symbol").classes("min-w-[150px]")
                        setup_filter = ui.select(setup_options, value="ALL", label="Setup").classes("min-w-[170px]")
                        status_filter = ui.select(status_options, value="ALL", label="Status").classes("min-w-[180px]")
                        reason_filter = ui.select(reason_group_options, value="ALL", label="Reason Group").classes(
                            "min-w-[190px]"
                        )
                        year_filter = ui.select(year_options, value="ALL", label="Year").classes("min-w-[120px]")
                        show_all_switch = ui.switch("Show all rows", value=False)

                    cap_label = ui.label("").classes("text-xs text-slate-500")

                    with ui.expansion("Taken Setups", icon="check_circle").classes("w-full"):
                        taken_table = ui.table(
                            columns=[
                                {"name": "candidate_key", "label": "Candidate", "field": "candidate_key"},
                                {"name": "symbol", "label": "Symbol", "field": "symbol"},
                                {"name": "setup_type", "label": "Setup", "field": "setup_type"},
                                {"name": "trade_day", "label": "Trade Day", "field": "trade_day"},
                                {"name": "entry_stage", "label": "Stage", "field": "entry_stage"},
                                {"name": "linked_trade_id", "label": "Trade IDs", "field": "linked_trade_id"},
                                {
                                    "name": "linked_trade_pnl_net",
                                    "label": "Linked PnL Net",
                                    "field": "linked_trade_pnl_net",
                                },
                            ],
                            rows=[],
                            row_key="_decision_row_id",
                            pagination=20,
                        ).classes("w-full")

                    with ui.expansion("Not Taken Setups", icon="cancel").classes("w-full"):
                        rejected_table = ui.table(
                            columns=[
                                {"name": "candidate_key", "label": "Candidate", "field": "candidate_key"},
                                {"name": "symbol", "label": "Symbol", "field": "symbol"},
                                {"name": "setup_type", "label": "Setup", "field": "setup_type"},
                                {"name": "trade_day", "label": "Trade Day", "field": "trade_day"},
                                {"name": "entry_stage", "label": "Stage", "field": "entry_stage"},
                                {"name": "status", "label": "Status", "field": "status"},
                                {"name": "final_reason_group", "label": "Reason Group", "field": "final_reason_group"},
                                {"name": "final_reason_label", "label": "Final Reason", "field": "final_reason_label"},
                                {
                                    "name": "final_reason_message",
                                    "label": "Message",
                                    "field": "final_reason_message",
                                },
                                {"name": "rejection_count", "label": "Reject #", "field": "rejection_count"},
                                {"name": "submission_count", "label": "Submit #", "field": "submission_count"},
                            ],
                            rows=[],
                            row_key="_decision_row_id",
                            pagination=20,
                        ).classes("w-full")

                    with ui.expansion("Pre-Setup Rejections", icon="filter_alt").classes("w-full"):
                        scanner_table = ui.table(
                            columns=[
                                {"name": "symbol", "label": "Symbol", "field": "symbol"},
                                {"name": "trade_day", "label": "Trade Day", "field": "trade_day"},
                                {"name": "reason_group", "label": "Reason Group", "field": "reason_group"},
                                {"name": "reason_label", "label": "Reason", "field": "reason_label"},
                                {"name": "message", "label": "Message", "field": "message"},
                            ],
                            rows=[],
                            row_key="_scanner_row_id",
                            pagination=20,
                        ).classes("w-full")

                    row_cap = 2000

                    def apply_setup_decision_filters() -> None:
                        filtered = filter_setup_decision_rows(
                            setup_decisions,
                            symbol=str(symbol_filter.value or "ALL"),
                            setup_type=str(setup_filter.value or "ALL"),
                            status=str(status_filter.value or "ALL"),
                            reason_group=str(reason_filter.value or "ALL"),
                            year=str(year_filter.value or "ALL"),
                        )
                        scanner_filtered = filter_scanner_rejection_rows(
                            scanner_rejections,
                            symbol=str(symbol_filter.value or "ALL"),
                            reason_group=str(reason_filter.value or "ALL"),
                            year=str(year_filter.value or "ALL"),
                        )

                        taken_rows = [row for row in filtered if str(row.get("status", "")).lower() == "taken"]
                        not_taken_rows = [row for row in filtered if str(row.get("status", "")).lower() != "taken"]

                        hidden_taken = 0
                        hidden_not_taken = 0
                        hidden_scanner = 0
                        if not bool(show_all_switch.value):
                            if len(taken_rows) > row_cap:
                                hidden_taken = len(taken_rows) - row_cap
                                taken_rows = taken_rows[:row_cap]
                            if len(not_taken_rows) > row_cap:
                                hidden_not_taken = len(not_taken_rows) - row_cap
                                not_taken_rows = not_taken_rows[:row_cap]
                            if len(scanner_filtered) > row_cap:
                                hidden_scanner = len(scanner_filtered) - row_cap
                                scanner_filtered = scanner_filtered[:row_cap]

                        taken_table.rows = taken_rows
                        taken_table.update()
                        rejected_table.rows = not_taken_rows
                        rejected_table.update()
                        scanner_table.rows = scanner_filtered
                        scanner_table.update()

                        hidden_total = hidden_taken + hidden_not_taken + hidden_scanner
                        if hidden_total > 0:
                            cap_label.text = (
                                f"Showing up to {row_cap} rows per table. "
                                f"Select 'Show all rows' to load {hidden_total} more."
                            )
                        else:
                            cap_label.text = ""

                    for control in (symbol_filter, setup_filter, status_filter, reason_filter, year_filter):
                        control.on("update:model-value", lambda _e=None: apply_setup_decision_filters())
                    show_all_switch.on("update:model-value", lambda _e=None: apply_setup_decision_filters())
                    apply_setup_decision_filters()
                else:
                    ui.label("No setup decision artifacts found for this run.").classes("text-slate-500")

            details_container.clear()
            with details_container:
                with ui.expansion("Run Config", icon="description").classes("w-full"):
                    ui.code(yaml.safe_dump(run_config or {}, sort_keys=False), language="yaml").classes("w-full")
                with ui.expansion("Run Manifest", icon="receipt_long").classes("w-full"):
                    ui.code(yaml.safe_dump(manifest or {}, sort_keys=False), language="yaml").classes("w-full")

        def on_run_select() -> None:
            if not run_select.value:
                return
            render_artifacts(int(run_select.value))

        run_select.on("update:model-value", lambda _: on_run_select())

        options = refresh_run_options()
        selected_id: int | None = None
        if run_id_hint and run_id_hint.isdigit():
            selected_id = int(run_id_hint)
        elif state.get_selected_run_id() is not None:
            selected_id = state.get_selected_run_id()
        elif options:
            selected_id = int(next(iter(options.keys())))

        if selected_id is not None and str(selected_id) in options:
            run_select.value = str(selected_id)
            render_artifacts(selected_id)

        live_job = {"job_id": job_id_hint, "announced": False}

        def poll_live_job() -> None:
            if not live_job["job_id"]:
                return
            job = backtest_service.get_job(str(live_job["job_id"]))
            if job is None:
                return
            progress.set_from_job(job)
            if job.status in {"ok", "error", "skipped"}:
                if not live_job["announced"]:
                    notify_type = "positive" if job.status == "ok" else "warning"
                    ui.notify(f"Run finished with status: {job.status}", type=notify_type)
                    live_job["announced"] = True
                live_job["job_id"] = None
                refresh_run_options()
                if job.run_id is not None:
                    run_select.value = str(job.run_id)
                    render_artifacts(job.run_id)
                elif job.error:
                    ui.notify(job.error, type="negative")

        ui.timer(1.0, poll_live_job)
