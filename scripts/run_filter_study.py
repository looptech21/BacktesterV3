"""Run or recheck the pre-registered WP14 quarterly LEAN portfolios."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from backtester.analysis.sessions import us_equity_sessions
from backtester.config import RunConfig
from backtester.engine.market_check import check_market_data
from backtester.engine.runner import run_pipeline
from backtester.engine.strategies.formation import PROFILES
from backtester.experiment import experiment_id, source_fingerprint
from backtester.paths import FROZEN_DATASET_ROOT

if __package__:
    from .prepare_formation_sample import SYMBOLS
    from .validate_formation_sample import ROOT, settings, validate
else:
    from prepare_formation_sample import SYMBOLS
    from validate_formation_sample import ROOT, settings, validate

TICKERS = sorted([*SYMBOLS, *"FB TWTR GE F GM C OXY SLB HAL DAL AAL M JWN KSS T WBA".split()])  # noqa: SIM905
FEED = FROZEN_DATASET_ROOT / "bars/5m"
QUARTERS = {
    "2019Q4": ("2019-10-01", "2019-12-31"),
    "2021Q1": ("2021-01-04", "2021-03-31"),
    "2022Q2": ("2022-04-01", "2022-06-30"),
    "2024Q1": ("2024-01-02", "2024-03-28"),
}
VARIANTS = (*PROFILES, "opening", "base")


def config_for(root, quarter, symbols, variant):
    level = variant if variant in ("opening", "base") else "high_20"
    profile = variant if level == "high_20" else "wp9"
    config = settings(symbols, *QUARTERS[quarter], FEED, level).model_dump()
    # WP17 diagnostic only. Preserve the original pre-registered WP14 matrix.
    if variant == "control_close":
        config["setups"]["common_breakout"]["confirm_close"] = True
        profile = "control"
    config["setups"]["common_breakout"]["formation_profile"] = profile
    config["run_name"] = f"wp14_{quarter}_{variant}"
    config["data"]["cache_root"] = root / "cache"
    config["output"]["dir"] = root / "runs"
    return RunConfig.model_validate(config)


def select(root, quarter):
    check = check_market_data(config_for(root, quarter, TICKERS, "control"))
    result = {}
    for symbol in TICKERS:
        info = check["symbols"][symbol]
        if info["unreadable_years"]:
            raise ValueError(f"{quarter} unreadable {symbol}")
        if not info["first_bar_utc"]:
            result[symbol] = "absent"
        elif info["affected_days"] or info["warmup_sessions"] != check["required_sessions"]:
            result[symbol] = "incomplete"
        elif any(s["date"] > check["start"] and not s["factor"].is_integer() for s in info["splits"]):
            result[symbol] = "fractional"
        else:
            result[symbol] = "complete"
    return result


def quarter_days(quarter):
    return [str(d) for d in us_equity_sessions(*(date.fromisoformat(x) for x in QUARTERS[quarter]))]


def audited(folder, config, days):
    symbols = config.resolved_tickers()
    case = validate(folder, symbols, days)
    if case["evidence"]["experiment_id"] != experiment_id(config):
        raise ValueError(f"{folder} incorrect settings")
    debug = json.loads((folder / "lean_runtime_debug.json").read_bytes())
    if debug["local_positions_end"]:
        raise ValueError(f"{folder} open position")
    trace = json.loads((folder / "setup_trace.json").read_bytes())
    scans = [e for e in trace if e["event_type"] in ("formation_evaluated", "scanner_rejected")]
    if len(scans) != len(symbols) * len(days) or any(e["scan_day"] >= e["trade_day"] for e in scans):
        raise ValueError(f"{folder} missing or invalid scans")
    if sum(bool(e["evidence"].get("accepted")) for e in scans) != case["setups"]:
        raise ValueError(f"{folder} filter log mismatch")
    for path in folder.glob("failed-data-requests-*.txt"):
        if "_trade.zip" in path.read_text(encoding="utf-8"):
            raise ValueError(f"{folder} missing trade feed")
    return case


def execute(job):
    root, quarter, variant, symbols, source, verify = job
    config = config_for(root, quarter, symbols, variant)
    index = root / f"{quarter}_{variant}.json"
    if index.exists():
        saved = json.loads(index.read_bytes())
        folder = root / "runs" / saved["directory"]
    elif verify:
        raise FileNotFoundError(index)
    else:
        saved = None
        run = run_pipeline(config, repo_root=ROOT)
        folder = run.run_dir
        if run.status != "ok":
            raise ValueError(f"{folder} {run.error}")
    case = audited(folder, config, quarter_days(quarter))
    if any(case["evidence"][k] != v for k, v in source.items()):
        raise ValueError(f"Different source for {folder}")
    if saved is not None:
        if case != saved:
            raise ValueError(f"Modified evidence for {folder}")
    else:
        with index.open("x", encoding="utf-8") as file:
            json.dump(case, file, indent=2)
    print("verified", folder.name, flush=True)
    return case["evidence"]


def run(root, quarters, variants, jobs, verify):
    root = root.resolve()
    plan = root / "plan.json"
    if plan.exists():
        frozen = json.loads(plan.read_bytes())
    elif verify:
        raise FileNotFoundError(plan)
    else:
        root.mkdir(parents=True, exist_ok=True)
        frozen = dict(source=source_fingerprint(ROOT), selection={q: select(root, q) for q in QUARTERS})
        with plan.open("x", encoding="utf-8") as file:
            json.dump(frozen, file, indent=2)
    if not verify and frozen["source"] != source_fingerprint(ROOT):
        raise ValueError("New source requires a fresh root")
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for quarter in quarters:
            symbols = [s for s, status in frozen["selection"][quarter].items() if status == "complete"]
            print(quarter, len(symbols), symbols, flush=True)
            tasks = [(root, quarter, v, symbols, frozen["source"], verify) for v in variants]
            # Populate the shared content-addressed ZIP cache once. Windows
            # cannot atomically replace a ZIP while another worker reads it.
            evidence = [execute(tasks[0]), *pool.map(execute, tasks[1:])]
            for key in ("image", "data_sha256", "source_sha256", "revision"):
                if len({e[key] for e in evidence}) != 1:
                    raise ValueError(f"{quarter} mismatched {key}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--quarters", nargs="+", choices=QUARTERS, default=list(QUARTERS))
    parser.add_argument("--variants", nargs="+", choices=(*VARIANTS, "control_close"), default=VARIANTS)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    run(args.root, args.quarters, args.variants, args.jobs, args.verify)
