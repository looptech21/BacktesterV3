"""Fixed-list pilot on local, split-free, regular-session minute extracts."""

import argparse
import json
from pathlib import Path

from validate_reference import OUTPUT, ROOT

from backtester.config import RunConfig
from backtester.engine.runner import run_pipeline


def pilot_config(feed: Path, symbol: str, setup: str, mode: str, halts: Path | None) -> RunConfig:
    return RunConfig.model_validate(
        {
            "run_name": f"pilot_{symbol}_{setup}_{mode}",
            "data": {
                "parquet_root": feed.resolve() / "bars/1m",
                "lean_feed_scope": "rth",
                "cache_root": OUTPUT / "cache" / "pilot",
                "quality_mode": mode,
                "halts_file": halts,
            },
            "universe": {"tickers": [symbol]},
            "period": {"start_date": "2025-06-03", "end_date": "2025-07-30", "warmup": True},
            "setups": {
                "common_breakout": {"enabled": setup != "pivot"},
                "episodic_pivot": {"enabled": setup != "breakout"},
            },
            "runner": {"mode": "docker"},
            "output": {"dir": OUTPUT / "runs"},
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path, required=True, help="Root of a prepared one-minute extract")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--setup", choices=["pivot", "breakout", "both"], required=True)
    parser.add_argument("--mode", choices=["diagnostic", "acceptance"], default="diagnostic")
    parser.add_argument("--halts", type=Path)
    args = parser.parse_args()
    symbol = args.symbol.upper()
    config = pilot_config(args.feed, symbol, args.setup, args.mode, args.halts)
    result = run_pipeline(config, repo_root=ROOT)
    print(result.run_dir, flush=True)
    if result.status != "ok" or len(result.stages) != 5 or any(s.status != "ok" for s in result.stages):
        raise SystemExit(result.error or "Incomplete pipeline")
    debug = json.loads((result.run_dir / "lean_runtime_debug.json").read_bytes())
    required = 63 if args.setup == "pivot" else 103
    if debug["warmup_sessions"] != {symbol: required} or debug["daily_bars"] != 40:
        raise SystemExit("Wrong prior history or daily bar count")
    if debug["precomputed_indicator_hits"] or debug["precomputed_indicator_load_errors"]:
        raise SystemExit("Unexpected use of daily indicators")
    metrics = result.metrics
    if len(metrics["equity_dates"]) != 40 or metrics["missing_source_sessions"] or metrics["missing_equity_sessions"]:
        raise SystemExit("Incomplete portfolio coverage")
    print(
        "history",
        required,
        "sessions",
        len(metrics["equity_dates"]),
        "fills",
        metrics["num_fills"],
        "setups",
        metrics["num_setups"],
        metrics["quality_status"],
    )


if __name__ == "__main__":
    main()
