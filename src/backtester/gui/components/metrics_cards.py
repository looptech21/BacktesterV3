"""Separate portfolio outcomes from realized position statistics in Results."""

from __future__ import annotations

import math
from typing import Any

from nicegui import ui


def _fmt(value: Any, *, pct: bool = False, precision: int = 2) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return "—"
    if not math.isfinite(number):
        return "—"
    if pct:
        return f"{number * 100:.{precision}f}%"
    return f"{number:,.{precision}f}"


def _card_grid(cards: list[tuple[str, str]]) -> None:
    with ui.grid(columns=3).classes("w-full gap-3"):
        for title, value in cards:
            with ui.card().classes("w-full"):
                ui.label(title).classes("text-xs uppercase tracking-wider text-slate-500")
                ui.label(value).classes("text-2xl font-semibold")


class MetricsCards:
    def __init__(self) -> None:
        self.root = ui.column().classes("w-full gap-3")

    def set_metrics(self, metrics: dict[str, Any]) -> None:
        self.root.clear()
        m = metrics
        with self.root:
            if not m.get("portfolio_method"):
                if "num_trades" in m:
                    ui.label("Historical report · unverified trade interval").classes("font-semibold")
                    _card_grid(
                        [
                            ("Starting balance", _fmt(m.get("starting_balance"))),
                            ("Realized net PnL", _fmt(m.get("net_pnl"))),
                            ("Matched rows", _fmt(m.get("num_trades"), precision=0)),
                        ]
                    )
                return
            ui.label(f"Portfolio · {m['period_start']} to {m['period_end']} · USD").classes("text-lg font-semibold")
            ui.label(f"{m['valuation']}. Daily Sharpe assumes 252 sessions per year and 0% interest.")
            missing = m.get("missing_source_sessions")
            ui.label(
                f"Sessions without fills {m.get('sessions_without_fills')} · "
                f"Missing source dates {len(missing) if missing is not None else 'unknown'} · "
                f"Missing valuations {len(m.get('missing_equity_sessions', []))}"
            )
            _card_grid(
                [
                    ("Starting balance", _fmt(m.get("starting_balance"))),
                    ("Portfolio net PnL", _fmt(m.get("portfolio_net_pnl"))),
                    ("Total return", _fmt(m.get("total_return"), pct=True)),
                    ("CAGR", _fmt(m.get("cagr"), pct=True)),
                    ("Daily Sharpe", _fmt(m.get("sharpe"))),
                    ("Max drawdown", _fmt(m.get("max_drawdown_pct"), pct=True)),
                    ("Open PnL incl. fees", _fmt(m.get("unrealized_net_pnl"))),
                    ("Mean daily exposure", _fmt(m.get("exposure"), pct=True)),
                    ("Traded value / start", _fmt(m.get("turnover"), pct=True)),
                ]
            )
            ui.label("Executions and realized PnL · USD").classes("text-lg font-semibold")
            ui.label(f"First fill {m.get('first_fill_utc') or '—'} · Last fill {m.get('last_fill_utc') or '—'}")
            ui.label(
                f"{m['num_fills']} fills · {m['num_closed_lots']} matched rows · "
                f"{m['num_exit_orders']} exit orders · {m['num_partial_exits']} partial exits · "
                f"{m['num_setups_taken']} of {m['num_setups']} setups taken"
            )
            ui.label(
                f"{m['num_closed_positions']} closed positions · {m['num_open_positions']} open "
                f"({m['open_qty']} shares). Each entry order counts once. "
                "Win rate and profit factor use fully closed positions."
            )
            if m.get("small_sample"):
                ui.label("Small sample · fewer than 30 closed positions").classes("text-amber-600")
            pf = "No losses" if m.get("profit_factor_status") == "no_losses" else _fmt(m.get("profit_factor"))
            _card_grid(
                [
                    ("Realized gross PnL", _fmt(m.get("gross_pnl"))),
                    ("Realized net PnL", _fmt(m.get("net_pnl"))),
                    ("Fees on all fills", _fmt(m.get("fees"))),
                    ("Slippage in fill prices", _fmt(m.get("slippage"))),
                    ("Win rate", _fmt(m.get("win_rate"), pct=True)),
                    ("Profit factor", pf),
                ]
            )
