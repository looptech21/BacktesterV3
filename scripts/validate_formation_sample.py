"""Run paired WP9 and 20-session breakouts on the same fixed-list evaluation grid."""

import argparse
import hashlib
import json
import math
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from backtester.analysis.reference_windows import reference_settings
from backtester.analysis.sessions import regular_close_minute, us_equity_sessions
from backtester.config import RunConfig
from backtester.engine.market_check import check_market_data
from backtester.engine.runner import run_pipeline
from backtester.experiment import canonical_json, experiment_id
from backtester.paths import FROZEN_DATASET_ROOT

if __package__:
    from .check_run_fees import reconcile
    from .prepare_formation_sample import SYMBOLS
else:
    from check_run_fees import reconcile
    from prepare_formation_sample import SYMBOLS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/validation"
CONTROLS = {
    "retry": {"reentry_after_stop": True},
    "protect": {"breakeven_after_2r": True},
    "trend": {"partial_exit_enabled": False},
}


def settings(tickers, start, end, feed, mode):
    setups = reference_settings("breakout", "wp9").model_dump()
    setups["common_breakout"].update(
        breakout_level_mode="high_20" if mode in CONTROLS else mode,
        entry_ladder_minutes=[5],
        **CONTROLS.get(mode, {}),
    )
    return RunConfig.model_validate(
        {
            "run_name": f"wp13_{feed.name}_{start}_{mode}",
            "data": dict(
                parquet_root=feed,
                cache_root=OUT / "cache/wp13",
                lean_feed_scope="rth",
                split_adjustment_mode="none",
                quality_mode="acceptance",
            ),
            "period": dict(start_date=start, end_date=end, warmup=True),
            "universe": dict(tickers=tickers),
            "setups": setups,
            "execution": dict(max_position_fraction=0.1, reserve_trading_costs=True),
            "runner": dict(mode="docker"),
            "output": dict(dir=OUT / "runs"),
        }
    )


def coverage(start, end, feed):
    if feed.name == "1m":
        selection = json.loads((feed.parent.parent / "coverage.json").read_bytes())
        if selection["start"] != str(start) or selection["end"] != str(end) or set(selection["status"]) != set(SYMBOLS):
            raise ValueError("Unexpected coverage study")
        return selection["status"]
    # Uses the full 103 sessions for both cohorts. No later PnL or signals enter this screen.
    check = check_market_data(settings(SYMBOLS, start, end, feed, "opening"))
    status = {}
    for symbol in SYMBOLS:
        info = check["symbols"].get(symbol)
        if not info or "unreadable_years" not in info:
            raise ValueError(f"Unable to check {symbol}: {check['errors'][:3]}")
        if info["unreadable_years"]:
            status[symbol] = "unreadable"
        elif not info["first_bar_utc"]:
            status[symbol] = "absent"
        elif info["affected_days"] or info["warmup_sessions"] != check["required_sessions"]:
            status[symbol] = "incomplete"
        elif any(s["date"] > str(start) and not float(s["factor"]).is_integer() for s in info["splits"]):
            status[symbol] = "fractional split"
        else:
            status[symbol] = "complete"
    return status


def verify_marks(folder, fills, metrics):
    """Reconstruct daily portfolio marks using the actual last trade bar of each held symbol."""
    inventory = Counter()
    cash = metrics["starting_balance"]
    by_day = defaultdict(list)
    for row in fills:
        day = datetime.fromisoformat(row["fill_ts_utc"]).astimezone(ZoneInfo("America/New_York")).date()
        by_day[str(day)].append(row)
    for day, expected in zip(metrics["equity_dates"], metrics["equity_curve"], strict=True):
        for row in by_day.pop(day, []):
            inventory[row["symbol"]] += row["fill_quantity"]
            cash -= row["fill_quantity"] * row["fill_price"] + row["fee"]
            if inventory[row["symbol"]] < 0:
                raise ValueError("Negative inventory")
        value = cash
        for symbol, qty in inventory.items():
            if not qty:
                continue
            directory = folder / "lean_data/equity/usa/minute" / symbol.lower()
            with zipfile.ZipFile(directory / (day.replace("-", "") + "_trade.zip")) as feed:
                (name,) = feed.namelist()
                last = feed.read(name).splitlines()[-1].split(b",")
            # Both feeds use LEAN minute timestamps at the bar end minus one minute.
            if int(last[0]) != (regular_close_minute(date.fromisoformat(day)) - 1) * 60000:
                raise ValueError("Closing bar missing")
            value += qty * int(last[4]) / 10000
        if not math.isclose(value, expected, abs_tol=0.01, rel_tol=0):
            raise ValueError(f"{day}: daily portfolio mark differs from the feed")
    if by_day or any(inventory.values()):
        raise ValueError("Incomplete inventory history")


def verify_orders(fills, orders, events, check):
    """This experiment expects one submission and one full execution per market order."""
    intents = {row["order_id"]: row for row in orders}
    journal = {(row["order_id"], row["event_seq"]): row for row in events}
    if len(fills) != len(orders) or len(events) != 2 * len(fills):
        raise ValueError("Unexpected order count or partial execution")
    ts = datetime.fromisoformat
    for row in fills:
        order = intents.pop(row["order_id"], None)
        event = journal.pop((row["order_id"], row["event_seq"]), None)
        if (
            not order
            or not event
            or order["terminal_status"] != "filled"
            or event["order_status"] != "filled"
            or any(order[k] != row[k] for k in ("symbol", "role", "setup_lot_id", "intent_id"))
            or any(event[k] != row[k] for k in ("symbol", "fill_price", "fee", "fill_quantity", "event_ts_utc"))
            or ts(order["signal_ts_utc"]) != ts(row["signal_ts_utc"])
            or ts(order["submit_ts_utc"]) != ts(row["submit_ts_utc"])
            or ts(event["event_ts_utc"]) != ts(row["fill_ts_utc"])
            or not ts(row["signal_ts_utc"]) < ts(order["earliest_exec_ts_utc"]) <= ts(row["submit_ts_utc"])
            or not ts(row["submit_ts_utc"])
            <= ts(row["fill_ts_utc"])
            <= ts(check["symbols"][row["symbol"]]["last_bar_utc"])
        ):
            raise ValueError("Unmatched order or fill outside observed market")
    if Counter(i["order_id"] for i in journal.values() if i["order_status"] == "submitted") != Counter(
        i["order_id"] for i in orders
    ):
        raise ValueError("Missing order submission")


def validate(folder, symbols, days):

    def read(name):
        return json.loads((folder / f"{name}.json").read_bytes())

    manifest = read("run_manifest")
    stages = manifest["stages"]
    if (
        manifest["status"] != "ok"
        or [s["stage"] for s in stages] != ["convert", "lean", "parse", "match", "metrics"]
        or any(s["status"] != "ok" for s in stages)
    ):
        raise ValueError("Incomplete LEAN run")
    config = RunConfig.model_validate(read("run_config"))
    quality = read("data_quality")
    evidence = manifest["execution_evidence"]
    if (
        manifest["parameters"] != read("run_config")
        or manifest["experiment_id"] != evidence["experiment_id"]
        or evidence["experiment_id"] != experiment_id(config)
        or not evidence["image"]
        or not evidence["source_sha256"]
        or evidence["data_sha256"] != hashlib.sha256(canonical_json(quality).encode()).hexdigest()
    ):
        raise ValueError("Inconsistent execution evidence")
    debug = read("lean_runtime_debug")
    check = manifest["data_check"]
    metrics = read("metrics_summary")
    if (
        sorted(manifest["universe"]) != sorted(symbols)
        or debug["daily_bars"] != len(symbols) * len(days)
        or debug["precomputed_indicator_hits"]
        or debug["precomputed_indicator_load_errors"]
        or metrics["equity_dates"] != days
        or metrics["starting_balance"] != config.execution.initial_cash
        or metrics["portfolio_status"] != "complete"
        or debug["lean_positions_end"]
        or read("open_lots")
        or check["errors"]
    ):
        raise ValueError("Invalid daily, portfolio or order coverage")
    for symbol in symbols:
        info = check["symbols"][symbol]
        if (
            info["last_bar_utc"][:10] != days[-1]
            or info["affected_days"]
            or info["unreadable_years"]
            or info["warmup_sessions"] != check["required_sessions"]
        ):
            raise ValueError(f"Incomplete bars for {symbol}")
    fills = read("lean_fills_raw")
    verify_orders(fills, read("lean_order_intents"), read("lean_order_events_raw"), check)
    verify_marks(folder, fills, metrics)
    if fills and any(abs(raw - matched) > 1e-6 for raw, matched in reconcile(folder).values()):
        raise ValueError("Fee mismatch")
    cash = sum(-f["fill_price"] * f["fill_quantity"] - f["fee"] for f in fills)
    if abs(cash - metrics["net_pnl"]) > 1e-5 or abs(cash - metrics["portfolio_net_pnl"]) > 0.01:
        raise ValueError("Cash flow mismatch")
    source_files = {i["path"]: i["sha256"] for i in quality["inputs"]}
    return dict(
        directory=folder.name,
        evidence=evidence,
        sources=source_files,
        setups=metrics["num_setups"],
        buys=metrics["num_entry_fills"],
        fills=len(fills),
        forced=sum(f["exit_reason"] == "force_flatten_end" for f in fills),
        net=metrics["net_pnl"],
        reasons=read("setup_decision_summary")["reason_counts"],
    )


def check_pair(pair, mode):
    case = pair[mode]
    control = pair["high_20" if mode in CONTROLS else "opening"]
    if case["sources"] != control["sources"] or any(
        case["evidence"][k] != control["evidence"][k] for k in ("revision", "source_sha256", "image", "tickers")
    ):
        raise ValueError("Matched source, ticker, code and image evidence required")
    if mode in CONTROLS and case["evidence"]["data_sha256"] != control["evidence"]["data_sha256"]:
        raise ValueError("Management tests require the same warm-up and data hash")


def verify_report(path):
    """Recheck saved evidence without running Docker or changing the report."""
    report = json.loads(path.read_bytes())
    start, end = (date.fromisoformat(report[k]) for k in ("start", "end"))
    days = [str(d) for d in us_equity_sessions(start, end)]
    symbols = [s for s in SYMBOLS if report["status"][s] == "complete"]
    pair = report["cases"]
    if report["days"] != days or set(pair) not in (
        {"opening", "high_20"},
        {"opening", "high_20", "base"},
        {"high_20", *CONTROLS},
    ):
        raise ValueError("Unexpected comparison set or dates")
    print(path.name, len(symbols), "symbols")
    candidates, buys = {}, {}
    for mode, case in pair.items():
        folder = OUT / "runs" / case["directory"]
        feed = Path(json.loads((folder / "run_config.json").read_bytes())["data"]["parquet_root"])
        if (
            feed.name != report["resolution"]
            or case["evidence"]["experiment_id"] != experiment_id(settings(symbols, start, end, feed, mode))
            or validate(folder, symbols, days) != case
        ):
            raise ValueError(f"Report differs from saved run for {mode}")
        if mode != "high_20" or "opening" in pair:
            check_pair(pair, mode)
        trace = json.loads((folder / "setup_trace.json").read_bytes())
        fills = json.loads((folder / "lean_fills_raw.json").read_bytes())
        candidates[mode] = {(i["symbol"], i["trade_day"]) for i in trace if i["event_type"] == "candidate_created"}
        buys[mode] = {(i["symbol"], i["trade_day"]) for i in fills if i["role"] == "entry"}
        print(mode, case["buys"], "buys,", case["forced"], "forced,", round(case["net"], 2), "net")
        if mode == "retry":
            decisions = json.loads((folder / "setup_decisions.json").read_bytes())
            print(
                "retries",
                Counter(
                    i["final_reason_code"] or i["status"] for i in decisions if i["setup_lot_id"].endswith("|retry")
                ),
            )
        if mode == "protect":
            print("stops raised", sum(i["event_type"] == "stop_raised" for i in trace))
    if "opening" in pair:
        print("high_20 entries missing WP9 candidate", len(buys["high_20"] - candidates["opening"]))
        print("same symbol and session", sorted(buys["high_20"] & buys["opening"]))


def compare(start, end, feed, modes, previous=None):
    days = [str(d) for d in us_equity_sessions(start, end)]
    status = coverage(start, end, feed)
    symbols = [s for s in SYMBOLS if status[s] == "complete"]
    print(start, end, feed.name, Counter(status.values()), flush=True)
    if not symbols:
        raise ValueError("No matching complete histories")
    pair = {}
    if previous:
        ref = json.loads(previous.read_bytes())
        if (ref["start"], ref["end"], ref["resolution"], ref["status"]) != (str(start), str(end), feed.name, status):
            raise ValueError("Reference period, resolution or universe differs")
        pair["high_20"] = ref["cases"]["high_20"]
        expected = experiment_id(settings(symbols, start, end, feed, "high_20"))
        if pair["high_20"]["evidence"]["experiment_id"] != expected:
            raise ValueError("Unexpected control parameters")
        if validate(OUT / "runs" / pair["high_20"]["directory"], symbols, days) != pair["high_20"]:
            raise ValueError("Control report differs from the saved run")
    for mode in modes:
        result = run_pipeline(settings(symbols, start, end, feed, mode), repo_root=ROOT)
        print(result.run_dir, flush=True)
        if result.status != "ok":
            raise ValueError(result.error or "Incomplete LEAN run")
        pair[mode] = validate(result.run_dir, symbols, days)
        case = pair[mode]
        print(mode, case["setups"], case["buys"], round(case["net"], 2), flush=True)
        check_pair(pair, mode)
    report = dict(start=start, end=end, resolution=feed.name, status=status, days=days, cases=pair)
    label = "management" if previous else feed.name
    path = OUT / f"wp13-{start}-{label}-{uuid4().hex[:10]}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, default=str)
    print(path, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument(
        "--minutes", type=Path, help="Prepared primary extract. Default uses the frozen five-minute feed"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verify", nargs="+", type=Path, help="Audit saved comparison reports without Docker")
    group.add_argument("--include-base", action="store_true")
    group.add_argument("--management-of", type=Path, help="Paired report supplying the high_20 control")
    args = parser.parse_args()
    if args.verify:
        if args.start or args.end or args.minutes:
            parser.error("--verify uses dates and inputs from saved reports")
        for path in args.verify:
            verify_report(path)
        parser.exit()
    if not args.start or not args.end or args.start > args.end:
        parser.error("Provide --start and --end in chronological order")
    root = args.minutes.resolve() / "bars/1m" if args.minutes else FROZEN_DATASET_ROOT / "bars/5m"
    modes = list(CONTROLS) if args.management_of else ["opening", "high_20"] + (["base"] if args.include_base else [])
    compare(args.start, args.end, root, modes, args.management_of)
