"""Inspect the matched lots of a single saved run without changing the run's metrics."""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from nicegui import ui

from backtester.gui.components.metrics_cards import _fmt

Row = dict[str, Any]
NY = ZoneInfo("America/New_York")
CSV_FIELDS = (
    "trade_id",
    "experiment_id",
    "symbol",
    "setup_type",
    "setup_lot_id",
    "entry_stage",
    "entry_order_id",
    "entry_order_event_id",
    "exit_order_id",
    "exit_order_event_id",
    "entry_signal_ts_utc",
    "entry_fill_ts_utc",
    "exit_fill_ts_utc",
    "qty",
    "entry_price",
    "exit_price",
    "holding_minutes",
    "entry_fee",
    "exit_fee",
    "slippage",
    "pnl_before_slippage",
    "pnl_gross",
    "pnl_net",
    "return_pct",
    "exit_reason",
)


def _number(value: Any) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if math.isfinite(n) else None


def _local_time(value: Any) -> str:
    try:
        stamp = datetime.fromisoformat(str(value))
        if stamp.tzinfo is not None:
            return stamp.astimezone(NY).strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, OverflowError):
        pass
    return "—"


def trade_row_id(trade: Row, index: int) -> str:
    value = trade.get("trade_id")
    return f"trade_{index}" if value in (None, "") else str(value)


def journal_rows(trades: list[Row]) -> list[Row]:
    """Keep an immutable index into the original list even for missing or repeated trade IDs."""
    rows = []
    for index, trade in enumerate(trades):
        net = _number(trade.get("pnl_net"))
        outcome = "Unknown" if net is None else "Profit" if net > 0 else "Loss" if net < 0 else "Flat"
        rows.append(
            {
                "_index": index,
                "trade_id": trade_row_id(trade, index),
                "symbol": str(trade.get("symbol") or "—").upper(),
                "setup": str(trade.get("setup_type") or "—").replace("_", " ").title(),
                "exit_reason": str(trade.get("exit_reason") or "—").replace("_", " ").capitalize(),
                "entry": _local_time(trade.get("entry_fill_ts_utc")),
                "exit": _local_time(trade.get("exit_fill_ts_utc")),
                "qty": _number(trade.get("qty")),
                "net": net,
                "return_pct": _number(trade.get("return_pct")),
                "outcome": outcome,
            }
        )
    return rows


def filter_lots(rows: list[Row], filters: dict[str, str | None], linked: set[str] | None = None) -> list[Row]:
    return [
        row
        for row in rows
        if (linked is None or row["trade_id"] in linked)
        and all(not value or row[key] == value for key, value in filters.items())
    ]


def journal_csv(trades: list[Row], rows: list[Row]) -> bytes:
    """Export only filtered lots, retaining recorded UTC stamps and numeric precision."""

    def safe_cell(value: Any) -> Any:
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(CSV_FIELDS)
    for row in rows:
        trade = trades[row["_index"]]
        writer.writerow([safe_cell(trade.get(key)) for key in CSV_FIELDS])
    return stream.getvalue().encode("utf-8-sig")


def _lot_details(trade: Row, row: Row) -> None:
    entry_fee, exit_fee = (_number(trade.get(k)) for k in ("entry_fee", "exit_fee"))
    fees = entry_fee + exit_fee if entry_fee is not None and exit_fee is not None else None
    with ui.row().classes("w-full items-center justify-between"):
        ui.label(f"{row['symbol']}  ·  {row['trade_id']}  ·  {row['setup']}").classes("font-semibold text-lg")
        ui.label(f"{_fmt(row['qty'], precision=0)} shares  ·  {row['exit_reason']}").classes("text-slate-500")
    with ui.element("div").classes("w-full grid grid-cols-1 md:grid-cols-3 gap-3"):
        for name, time, caption in (
            ("Signal", _local_time(trade.get("entry_signal_ts_utc")), f"Stage {trade.get('entry_stage') or '—'}"),
            (
                "Entry",
                row["entry"],
                f"Order #{trade.get('entry_order_id') or '—'} · {_fmt(trade.get('entry_price'), precision=4)} USD",
            ),
            (
                "Exit",
                row["exit"],
                f"Order #{trade.get('exit_order_id') or '—'} · {_fmt(trade.get('exit_price'), precision=4)} USD",
            ),
        ):
            with ui.column().classes("gap-0 border-l-2 border-sky-500 pl-3"):
                ui.label(name).classes("text-xs uppercase tracking-wide text-slate-500")
                ui.label(time).classes("font-medium tabular-nums")
                ui.label(caption).classes("text-sm text-slate-500")
    with ui.row().classes("w-full gap-x-6 gap-y-1 text-sm tabular-nums"):
        for name, value in (
            ("Gross", trade.get("pnl_gross")),
            ("Fees", fees),
            ("Net", row["net"]),
            ("Slippage in prices", trade.get("slippage")),
        ):
            ui.label(f"{name}  {_fmt(value, precision=3)} USD").classes("font-semibold" if name == "Net" else "")


class TradeJournal:
    """Per-run UI. All views share one filtered collection and one selected source row."""

    def __init__(self, run_id: int, trades: list[Row], on_trade: Callable[[Row | None], None]) -> None:
        self.trades = trades
        self.rows = journal_rows(trades)
        self.on_trade = on_trade
        self.linked: set[str] | None = None
        self.filters: dict[str, ui.select] = {}
        self.visible: list[Row] = []

        with ui.card().classes("w-full gap-3"):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label("Matched lots").classes("text-lg font-semibold")
                with ui.row().classes("gap-1"):
                    ui.button("Reset", icon="restart_alt", on_click=self.reset).props("flat no-caps")
                    self.export = ui.button(
                        "Export CSV",
                        icon="download",
                        on_click=lambda: ui.download(journal_csv(trades, self.visible), f"run-{run_id}-lots.csv"),
                    ).props("outline no-caps")
            with ui.element("div").classes("w-full grid grid-cols-2 md:grid-cols-4 gap-3"):
                for key, label in (
                    ("symbol", "Symbol"),
                    ("setup", "Setup"),
                    ("outcome", "Outcome"),
                    ("exit_reason", "Exit reason"),
                ):
                    options = sorted({row[key] for row in self.rows})
                    select = (
                        ui.select(options, label=label, clearable=True)
                        .props("outlined dense")
                        .classes("w-full min-w-0")
                    )
                    select.on("update:model-value", self.refresh)
                    self.filters[key] = select
            self.summary = ui.label().classes("text-sm font-medium tabular-nums")
            self.linked_label = ui.label("Showing lots linked to the selected setup. Reset to view all lots.").classes(
                "text-sm text-slate-500"
            )
            self.table = (
                ui.table(
                    columns=[
                        {"name": key, "label": label, "field": key, "align": align, "sortable": True}
                        for key, label, align in (
                            ("trade_id", "Trade ID", "left"),
                            ("symbol", "Symbol", "left"),
                            ("setup", "Setup", "left"),
                            ("entry", "Entry (NY)", "left"),
                            ("exit", "Exit (NY)", "left"),
                            ("qty", "Shares", "right"),
                            ("net", "Net USD", "right"),
                            ("return_pct", "Price change", "right"),
                            ("exit_reason", "Exit reason", "left"),
                        )
                    ],
                    rows=[],
                    row_key="_index",
                    pagination=5,
                    selection="single",
                    on_select=lambda e: self.select(e.selection[0]["_index"] if e.selection else None),
                )
                .props('flat dense no-data-label="No lots match these filters"')
                .classes("bt-journal w-full tabular-nums bg-transparent")
            )
            self.table.add_slot(
                "body-cell-net",
                """
                <q-td :props="props" class="text-weight-bold"
                    :class="props.value > 0 ? 'bt-profit' : props.value < 0 ? 'bt-loss' : ''">
                    {{ props.value == null ? '—' : props.value.toLocaleString('en-US',
                        {minimumFractionDigits:2, maximumFractionDigits:2}) }}
                </q-td>""",
            )
            self.table.add_slot(
                "body-cell-return_pct",
                """
                <q-td :props="props">{{ props.value == null ? '—' : (props.value * 100).toFixed(2) + '%' }}</q-td>""",
            )
            self.table.on("rowClick", lambda e: self.select(e.args), js_handler="(_, row) => emit(row._index)")
            ui.label("Times in New York. The CSV uses UTC. Partial exits can share one entry order.").classes(
                "text-xs text-slate-500"
            )
        self.detail = ui.card().classes("w-full gap-3")
        self.refresh()

    def reset(self, linked: set[str] | None = None) -> None:
        self.linked = linked
        for control in self.filters.values():
            control.value = None
        self.refresh()

    def refresh(self) -> None:
        filters = {key: control.value for key, control in self.filters.items()}
        self.visible = filter_lots(self.rows, filters, self.linked)
        self.linked_label.set_visibility(self.linked is not None)
        net = [r["net"] for r in self.visible]
        total = _fmt(math.fsum(net)) if net and None not in net else "—"
        self.summary.text = (
            f"{len(self.visible)} of {len(self.rows)} lots   ·   Realized net on shown lots   {total} USD"
        )
        self.export.set_enabled(bool(self.visible))
        self.table.rows = self.visible
        self.table.pagination = {**self.table.pagination, "page": 1, "sortBy": None, "descending": False}
        self.select(self.visible[0]["_index"] if self.visible else None)

    def select(self, index: int | None) -> None:
        row = next((r for r in self.visible if r["_index"] == index), None)
        self.table.selected = [row] if row is not None else []
        self.table.update()
        self.detail.clear()
        self.detail.set_visibility(row is not None)
        if row is None:
            self.on_trade(None)
            return
        trade = self.trades[row["_index"]]
        with self.detail:
            _lot_details(trade, row)
        self.on_trade(trade)
