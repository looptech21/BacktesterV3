"""Compare directly measured portfolio outcomes with one shared run selection."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go
from nicegui import ui

from backtester.analysis.comparison import RANK_METRICS, RunComparison, compare_runs
from backtester.gui.components.metrics_cards import _fmt
from backtester.gui.services.backtest_service import BacktestService


def _build_rows(comparison: RunComparison) -> list[dict[str, Any]]:
    rows = []
    selection = [(run, "") for run in comparison.ranked] + comparison.excluded
    for index, (run, reason) in enumerate(selection):
        m = run.metrics or {}
        rows.append(
            {
                "rank": None if reason else index + 1,
                "id": run.id,
                "run_name": run.run_name,
                "status": run.status,
                "quality": m.get("quality_status", "unverified"),
                "reason": reason,
                "positions": m.get("num_closed_positions"),
                "sample": "Under 30" if m.get("small_sample") else "",
                "total_return": _fmt(m.get("total_return"), pct=True),
                "cagr": _fmt(m.get("cagr"), pct=True),
                "sharpe": _fmt(m.get("sharpe")),
                "max_drawdown_pct": _fmt(m.get("max_drawdown_pct"), pct=True),
                "created_at": run.created_at[:19].replace("T", " "),
            }
        )
    return rows


def _build_equity_chart(comparison: RunComparison) -> go.Figure:
    """Plot exactly the first five ranked rows from the same persisted metrics."""
    fig = go.Figure()
    for run in comparison.ranked[:5]:
        fig.add_trace(
            go.Scatter(
                x=run.metrics["equity_dates"],
                y=run.metrics["equity_curve"],
                mode="lines+markers",
                marker={"size": 3},
                meta=run.id,
                name=f"#{run.id} {run.run_name}",
            )
        )
    fig.update_layout(
        xaxis_title="US trading session",
        yaxis_title="Portfolio value (USD)",
        height=400,
        margin={"l": 50, "r": 20, "t": 40, "b": 40},
    )
    return fig


def _query_param(name: str) -> str | None:
    try:
        return ui.context.client.request.query_params.get(name)
    except Exception:
        return None


def resolve_group_filter_default(group_options: dict[str, str], requested_group: str | None) -> str:
    if requested_group and requested_group in group_options:
        return requested_group
    return "all"


def render_compare_page(backtest_service: BacktestService) -> None:
    with ui.column().classes("w-full max-w-[1200px] mx-auto gap-4 p-4"):
        ui.label("Compare").classes("text-3xl font-bold")
        ui.label(
            "Ranked runs share a verified period, source, cost model and valuation method. "
            "Daily Sharpe uses 252 sessions and 0% interest. Ties use the run ID."
        )
        with ui.row().classes("w-full items-center gap-2"):
            groups = backtest_service.state.db.list_sweep_groups_stats()
            group_options = {"all": "All Runs"}
            for g in groups:
                gid = g["group_id"]
                group_options[gid] = f"Sweep {gid} ({g['run_count']} runs)"
            group_select = ui.select(
                label="Filter",
                options=group_options,
                value=resolve_group_filter_default(group_options, _query_param("group_id")),
            ).classes("min-w-[260px]")
            metric_select = ui.select(
                label="Rank by",
                options=RANK_METRICS,
                value="total_return",
            ).classes("min-w-[180px]")
            basis_select = ui.select(label="Comparison basis", options={}).classes("min-w-[360px]")

        content = ui.column().classes("w-full gap-4")
        labels = {
            "rank": "Rank",
            "id": "ID",
            "run_name": "Run",
            "status": "Status",
            "quality": "Quality",
            "reason": "Excluded because",
            "total_return": "Return",
            "cagr": "CAGR",
            "sharpe": "Sharpe",
            "max_drawdown_pct": "Max DD",
            "positions": "Closed positions",
            "sample": "Sample",
            "created_at": "Created",
        }

        def _refresh() -> None:
            content.clear()
            selected_group = group_select.value
            if selected_group and selected_group != "all":
                runs = backtest_service.state.db.list_runs_by_sweep_group(selected_group)
            else:
                runs = backtest_service.list_runs(limit=300)
            comparison = compare_runs(runs, metric=metric_select.value, group=basis_select.value)
            basis_select.set_options(comparison.groups, value=comparison.selected_group)
            basis_select.set_visibility(len(comparison.groups) > 1)
            with content, ui.card().classes("w-full"):
                ui.label(f"{len(comparison.ranked)} ranked of {len(runs)} runs").classes("text-lg font-semibold")
                if len(comparison.groups) > 1 and not comparison.selected_group:
                    ui.label("Select a comparison basis to rank compatible runs.")
                ui.table(
                    columns=[{"name": k, "label": v, "field": k} for k, v in labels.items()],
                    rows=_build_rows(comparison),
                    row_key="id",
                    pagination=20,
                ).classes("w-full")
            if comparison.ranked:
                with content, ui.card().classes("w-full"):
                    ui.label("Daily portfolio equity · first five ranked runs").classes("text-lg font-semibold")
                    ui.plotly(_build_equity_chart(comparison)).classes("w-full")
            with content, ui.card().classes("w-full"):
                options = {str(r.id): f"#{r.id} {r.run_name} ({r.status})" for r in runs if r.id is not None}
                run_select = ui.select(label="Choose Run", options=options).classes("min-w-[360px]")

                def on_open() -> None:
                    if not run_select.value:
                        ui.notify("Select a run first", type="warning")
                        return
                    ui.navigate.to(f"/results?run_id={int(run_select.value)}")

                ui.button("Open Results", on_click=on_open).props("color=primary")

        _refresh()
        for control in (group_select, metric_select, basis_select):
            control.on("update:model-value", lambda _: _refresh())
        ui.button("Refresh", on_click=_refresh, icon="refresh").props("flat color=primary")
