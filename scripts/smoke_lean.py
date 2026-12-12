"""Verify host conversion and, unless --prepare-only, a real LEAN run."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

import pyarrow.parquet as pq

from backtester.config import RunConfig
from backtester.engine.lean_runner import run_lean_docker
from backtester.engine.runner import run_pipeline
from backtester.paths import FROZEN_DATASET_ROOT


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true", help="Convert the data and write the container config")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    output = repo / "outputs" / "validation"
    preparation = output / "prepared" / uuid4().hex
    config = RunConfig.model_validate(
        {
            "run_name": "smoke_5m",
            "data": {
                "parquet_root": FROZEN_DATASET_ROOT / "bars/5m",
                "lean_data_root": preparation / "lean_data",
                "cache_root": output / "cache",
                "split_adjustment_mode": "none",
            },
            "universe": {"tickers": ["AAPL", "TSLA", "NVDA"]},
            "period": {"start_date": "2024-05-01", "end_date": "2024-05-31"},
            "runner": {"mode": "docker"},
            "setups": {
                "common_breakout": {"entry_ladder_minutes": [5, 60]},
                "episodic_pivot": {"entry_ladder_minutes": [5, 60]},
            },
            "output": {"dir": output / "runs"},
        }
    )
    print(config.model_dump_json(include={"data", "universe", "period", "runner"}, indent=2), flush=True)
    for symbol in config.resolved_tickers():
        source = config.data.parquet_root / f"symbol={symbol}" / "year=2024.parquet"
        if not source.is_file():
            raise SystemExit(f"Missing source: {source}")
        premarket = FROZEN_DATASET_ROOT / "features_premarket" / f"symbol={symbol}" / "year=2024.parquet"
        if not pq.read_metadata(premarket).num_rows:
            raise SystemExit(f"Empty premarket data: {premarket}")

    if args.prepare_only:
        from backtester.engine.data_converter import convert_parquet_to_lean
        from backtester.engine.runner import _to_conversion_config
        from backtester.experiment import experiment_id

        report = convert_parquet_to_lean(_to_conversion_config(config, config.resolved_tickers()))
        print(report)
        if report.unreadable_files or not (report.converted_files or report.skipped_files):
            raise SystemExit("Incomplete conversion")
        if report.quality.get("errors"):
            raise SystemExit(report.quality["errors"])
        preparation.mkdir(parents=True, exist_ok=True)
        prepared = run_lean_docker(config, preparation, experiment_id(config), repo, dry_run=True)
        print(f"Prepared {prepared.lean_config_path}. LEAN was not executed.")
        return

    result = run_pipeline(config, repo_root=repo, progress_callback=lambda _, msg, __: print(msg, flush=True))
    print(result.run_dir)
    for stage in result.stages:
        print(stage.stage, stage.status, stage.error or stage.detail)
    if result.status != "ok" or len(result.stages) != 5 or any(stage.status != "ok" for stage in result.stages):
        raise SystemExit(result.error or "Pipeline incomplete")
    if result.stages[0].detail.get("unreadable_files"):
        raise SystemExit("Unreadable data files")
    fills = json.loads((result.run_dir / "lean_fills_raw.json").read_text(encoding="utf-8"))
    if not isinstance(fills, list):
        raise SystemExit("Invalid LEAN fill output")
    debug = json.loads((result.run_dir / "lean_runtime_debug.json").read_text(encoding="utf-8"))
    history = json.loads((result.run_dir / "lean_daily_history_stats.json").read_text(encoding="utf-8"))
    for symbol in config.resolved_tickers():
        if history.get(symbol, {}).get("rows") != 22:
            raise SystemExit(f"Expected 22 May 2024 sessions for {symbol}")
    if debug.get("precomputed_indicator_hits") != 0 or debug.get("precomputed_indicator_load_errors"):
        raise SystemExit("Unexpected use of extended-session daily indicators. See lean_runtime_debug.json")
    # Premarket rows are requested only when evaluating an Episodic Pivot candidate.
    if debug.get("precomputed_premarket_load_errors") or debug.get("precomputed_premarket_misses"):
        raise SystemExit("Missing requested premarket data. See lean_runtime_debug.json")
    print(f"Premarket lookups served: {debug['precomputed_premarket_hits']}")
    for failures in result.run_dir.glob("failed-data-requests-*.txt"):
        missing = failures.read_text(encoding="utf-8").splitlines()
        if any(name.endswith("_trade.zip") for name in missing):
            raise SystemExit(f"Missing trade bars. See {failures}")
        if missing:
            print(f"Warning: {len(missing)} other data requests failed. See {failures}")
    print(f"LEAN processed {debug['daily_bars']} daily bars and produced {len(fills)} fills.")


if __name__ == "__main__":
    main()
