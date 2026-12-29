"""Shared preflight and historical quality views. Never re-read historical prices."""

from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from nicegui import ui

from backtester.analysis.market_data import coverage_csv

NY = ZoneInfo("America/New_York")


def _day(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(NY).date().isoformat()


def affected_sessions(check: dict, artifacts: dict) -> list[dict]:
    fills = artifacts.get("fills") or []
    lots = artifacts.get("open_lots") or []
    result = []
    for symbol, data in check.get("symbols", {}).items():
        for day in data.get("days", []):
            if not (day["missing_minutes"] or day["halt_conflicts"]):
                continue
            stamp = day["date"]
            orders = [
                str(f["order_id"])
                for f in fills
                if f.get("symbol") == symbol and f.get("fill_ts_utc") and _day(f["fill_ts_utc"]) == stamp
            ]
            remaining = sum(
                lot["remaining_qty"]
                for lot in lots
                if lot.get("symbol") == symbol
                and lot.get("entry_fill_ts_utc")
                and _day(lot["entry_fill_ts_utc"]) <= stamp
            )
            result.append(
                {
                    "id": f"{symbol}-{stamp}",
                    "Symbol": symbol,
                    "Date": stamp,
                    "Period": day["phase"],
                    "Unexplained (NY)": ", ".join(day["gaps"]) or "—",
                    "Halt (NY)": ", ".join(day["halts"]) or "—",
                    "Halt conflicts": day["halt_conflicts"],
                    "Order IDs": ", ".join(orders) or "—",
                    "Still open (qty)": remaining,
                }
            )
    return result


def _table(rows: list[dict]) -> None:
    if rows:
        columns = [{"name": k, "label": k, "field": k, "align": "left", "sortable": True} for k in rows[0] if k != "id"]
        ui.table(columns=columns, rows=rows, row_key="id", pagination=10).classes("w-full").props(
            "dense flat wrap-cells"
        )


def show_check(check: dict, artifacts: dict | None = None) -> None:
    status = check["status"]
    with ui.row().classes("w-full items-center gap-3"):
        ui.badge(status.upper(), color={"blocked": "negative", "warning": "warning", "ready": "positive"}[status])
        ui.label(
            f"{check['mode'].title()}  ·  {check['start']} – {check['end']}  ·  {check.get('source_minutes', '?')} min"
        ).classes("font-semibold")
        ui.button(
            "Export JSON",
            icon="download",
            on_click=lambda: ui.download(json.dumps(check, indent=2).encode(), "data-quality.json"),
        ).props("flat no-caps")
        ui.button(
            "Export CSV",
            icon="download",
            on_click=lambda: ui.download(coverage_csv(check["symbols"]).encode(), "sessions.csv"),
        ).props("flat no-caps")
    ui.label(check["source"]).classes("text-xs font-mono break-all")
    if check.get("listing_coverage") == "unverified_fixed_list":
        ui.label("Fixed list only. Historical listing and OTC status are unverified.").classes("text-amber-700")
    elif check.get("listing_coverage") == "as_of_scan":
        ui.label("Historical listings checked at the previous regular close. Unknown listings cannot enter.")
    ui.label(
        f"Full lookback {check['required_sessions']} sessions · Warm-up from {check.get('data_start', '?')}"
        if check["warmup"]
        else f"Warm-up off · Full lookback {check['required_sessions']} sessions"
    )
    for error in check["errors"]:
        ui.label(error).classes("text-red-600")
    for warning in check["warnings"]:
        ui.label(warning).classes("text-amber-700 dark:text-amber-300")
    rows = []
    for sym, data in check["symbols"].items():
        first, last = data.get("first_bar_utc"), data.get("last_bar_utc")
        rows.append(
            {
                "id": sym,
                "Symbol": sym,
                "Price scale": check.get("price_units", {}).get("price_scale", {}).get(sym, 1),
                "First (NY)": _day(first) if first else "—",
                "Last (NY)": _day(last) if last else "—",
                "Warm-up": data.get("warmup_sessions", 0),
                "Missing days": len(data.get("missing_sessions", []))
                if not data.get("unreadable_years")
                else "Unknown",
                "Affected days": data.get("affected_days"),
                "Unexplained min": data.get("unresolved_minutes"),
                "Halt min": data.get("halt_minutes"),
            }
        )
    _table(rows)
    issues = affected_sessions(check, artifacts or {})
    if issues:
        with ui.expansion(f"Inspect {len(issues)} affected symbol-days", icon="event").classes("w-full"):
            ui.label(
                "Times in New York. Order IDs are fills on the affected day. "
                "Open quantity counts lots entered by that date and still open at run end."
            ).classes("text-sm")
            _table(issues)


def show_saved_quality(artifacts: dict) -> None:
    quality = artifacts.get("data_quality")
    check = quality.get("preflight") if isinstance(quality, dict) else None
    if isinstance(check, dict) and "status" in check:
        show_check(check, artifacts)
    else:
        ui.label("No saved preflight. Historical coverage is unverified.")
        if quality:
            ui.button(
                "Export original report",
                icon="download",
                on_click=lambda: ui.download(json.dumps(quality, indent=2).encode(), "data-quality.json"),
            ).props("flat no-caps")
