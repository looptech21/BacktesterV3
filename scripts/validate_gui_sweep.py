"""Run the same minute fixture via the GUI service, then vary each cost separately."""

import argparse
import asyncio
import math
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from validate_reference import OUTPUT, reference_config

from backtester.config import RunConfig, SweepConfig
from backtester.gui.services.backtest_service import BacktestService
from backtester.gui.state import init_app_state
from backtester.sweep.grid import expand_sweep


async def wait_for_job(service: BacktestService, job_id: str) -> None:
    job = service.get_job(job_id)
    if not job or not job.task:
        raise RuntimeError("Job was not scheduled")
    await job.task
    if job.status != "ok":
        raise RuntimeError(f"{job.message} {job.error}")


def check_costs(directory: Path, artifacts: dict) -> None:
    config = RunConfig.model_validate(artifacts["run_config"])
    costs = config.execution
    fills = artifacts["fills"]
    if not fills or artifacts["open_lots"] or {f["symbol"] for f in fills} != {"AAPL", "QBTS"}:
        raise ValueError("Expected closed reference trades for both symbols")
    balances = {}
    net = 0.0
    for fill in fills:
        symbol = fill["symbol"]
        local = datetime.fromisoformat(fill["fill_ts_utc"]).astimezone(ZoneInfo("America/New_York"))
        minute = local - timedelta(minutes=1)
        if not 570 <= minute.hour * 60 + minute.minute < 960:
            raise ValueError("Execution uses an extended-hours source bar")
        path = directory / "lean_data/equity/usa/minute" / symbol.lower() / f"{minute:%Y%m%d}_trade.zip"
        with ZipFile(path) as archive:
            raw = archive.read(archive.namelist()[0])
        index = (minute.hour * 60 + minute.minute) * 60000
        (price,) = [int(row.split(b",")[4]) / 10000 for row in raw.splitlines() if row.startswith(f"{index},".encode())]
        signed = fill["fill_quantity"]
        if signed > 0 and balances.get(symbol, 0):
            raise ValueError("Unexpected scale-in")
        balances[symbol] = balances.get(symbol, 0) + signed
        fee = max(costs.min_commission, abs(signed) * costs.commission_per_share)
        slip = price * costs.slippage_bps / 10000
        actual = price + math.copysign(slip, signed)
        for key, expected in [("fee", fee), ("fill_price", actual), ("slippage", abs(signed) * slip)]:
            if not math.isclose(fill[key], expected, rel_tol=0, abs_tol=1e-8):
                raise ValueError(f"Order {fill['order_id']} failed {key} check")
        net -= actual * signed + fee
    if any(balances.values()) or abs(net - artifacts["metrics"]["portfolio_net_pnl"]) > 0.01:
        raise ValueError("Cash reconciliation failed")
    print(directory.name, len(fills), "fills", round(net, 6), "USD net", flush=True)


def check_reload(root: Path) -> None:
    service = BacktestService(init_app_state(root))
    variants = service.state.db.list_runs_by_sweep_group("reference")
    (single,) = [r for r in service.list_runs() if not r.sweep_group_id]
    if len(variants) != 4:
        raise ValueError("Incomplete sweep")
    results = []
    for run in [single, *variants]:
        if run.status != "ok" or len(run.stages) != 5 or any(s["status"] != "ok" for s in run.stages):
            raise ValueError(f"Failed stages: {run.error}")
        directory = Path(run.run_dir)
        artifacts = service.load_run_artifacts(directory)
        check_costs(directory, artifacts)
        if run.metrics != artifacts["metrics"]:
            raise ValueError("SQLite and stored metrics differ")
        results.append(artifacts)
    for field in ("fills", "trades", "metrics", "setup_decisions", "open_lots"):
        if results[0][field] != results[1][field]:
            raise ValueError(f"Replay differs: {field}")
    if results[0]["manifest"]["execution_evidence"] != results[1]["manifest"]["execution_evidence"]:
        raise ValueError("Source, data or execution identity changed during replay")
    for result, metric in zip(results[2:], ["fees", "fees", "slippage"], strict=True):
        if result["metrics"][metric] <= results[0]["metrics"][metric]:
            raise ValueError(f"Cost variation had no measurable effect: {metric}")


def check_views(root: Path) -> None:
    """Mount the three NiceGUI views on a copy and inspect the outgoing chart requests."""
    from nicegui import Client, ui

    from backtester.gui.pages.compare_page import render_compare_page
    from backtester.gui.pages.design_page import render_design_page
    from backtester.gui.pages.results_page import render_results_page
    from backtester.gui.services.config_service import ConfigService

    with TemporaryDirectory() as temp:
        source = sqlite3.connect((root.resolve() / "gui_state.db").as_uri() + "?mode=ro", uri=True)
        target = sqlite3.connect(Path(temp) / "gui_state.db")
        try:
            source.backup(target)
        finally:
            source.close()
            target.close()
        state = init_app_state(Path(temp))
        state.set_current_config(reference_config("pair"))
        service = BacktestService(state)
        with Client.auto_index_client as client, patch.object(ui, "run_javascript") as javascript:
            render_design_page(state, ConfigService(state), service)
            render_compare_page(service)
            render_results_page(state, service)
            labels = [e.text for e in client.elements.values() if isinstance(e, ui.label)]
            for label in ("Scenario Workbench", "0 ranked of 5 runs", "Quality restricted", "setups taken"):
                if not any(label in text for text in labels):
                    raise ValueError(f"Missing view content: {label}")
            if not any(".render(" in call.args[0] for call in javascript.call_args_list):
                raise ValueError("No chart rendering requested")
            print("NiceGUI views mounted on database copy. Browser JavaScript was not executed.")


async def main() -> Path:
    root = OUTPUT / "gui" / uuid4().hex
    print(root, flush=True)
    service = BacktestService(init_app_state(root))
    config = reference_config("pair")
    await wait_for_job(service, service.start_run(config))
    variants = [("reference", {}, config)]
    for field, value in [("commission_per_share", 0.025), ("min_commission", 1.1), ("slippage_bps", 6)]:
        grid = {"values": {f"execution.{field}": [value]}}
        variants.extend(expand_sweep(SweepConfig(base_config="inline", run_prefix=field, grid=grid), config))
    await wait_for_job(service, service.start_sweep(variants, "reference"))
    check_reload(root)
    return root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reload", type=Path, help="Check an existing reference group without starting LEAN")
    existing = parser.parse_args().reload
    if existing is None:
        existing = asyncio.run(main())
    else:
        if not (existing / "gui_state.db").is_file():
            raise SystemExit("Missing validation database")
        check_reload(existing)
    check_views(existing)
