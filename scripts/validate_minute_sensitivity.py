"""Separate the effect of 60 missing QBTS bars from the effect of switching feeds."""

import argparse
import json
from collections import Counter
from pathlib import Path
from uuid import uuid4

import pandas as pd
from check_run_fees import reconcile
from validate_reference import OUTPUT, ROOT, reference_config

from backtester.analysis.minute_audit import (
    exposed_minutes,
    indexed_bars,
    paired_reference,
    read_halts,
    read_reference,
    regular_minutes,
)
from backtester.config import RunConfig
from backtester.engine.runner import run_pipeline
from backtester.engine.selected_minutes import sha256_file

SYMBOL = "QBTS"
BAR_FILE = "symbol=QBTS/year=2025.parquet"
FIELDS = [
    "symbol",
    "role",
    "signal_ts_utc",
    "submit_ts_utc",
    "fill_ts_utc",
    "fill_quantity",
    "fill_price",
    "fee",
    "slippage",
    "exit_reason",
    "stop_price",
]


def run_case(
    case: str, name: str, feed: Path, output: Path, dropped: pd.DatetimeIndex, digest: str
) -> tuple[dict, list]:
    values = reference_config(case).model_dump()
    values["run_name"] = f"diagnostic_{case}_{name}"
    values["data"].update(parquet_root=feed, cache_root=output / "cache" / name)
    values["output"]["dir"] = output / "runs"
    result = run_pipeline(RunConfig.model_validate(values), repo_root=ROOT)
    directory = result.run_dir
    print(directory, flush=True)
    if result.status != "ok" or len(result.stages) != 5 or any(s.status != "ok" for s in result.stages):
        raise RuntimeError(result.error or "Incomplete execution")
    quality = json.loads((directory / "data_quality.json").read_bytes())
    if [row["sha256"] for row in quality["inputs"]] != [digest]:
        raise ValueError("Unexpected feed during comparison")
    stats = quality["symbols"][SYMBOL]
    expected_absent = 74 if name == "reference" else 134
    if stats["missing_regular_minutes"] != expected_absent or stats["regular_hours_rows"] != 40380 - expected_absent:
        raise ValueError("Unexpected session coverage after conversion")
    metrics = result.metrics
    if metrics["portfolio_status"] != "complete" or metrics["quality_status"] != "restricted":
        raise ValueError("Expected a fully valued diagnostic run")
    raw_fee, implied = reconcile(directory)[SYMBOL]
    if abs(raw_fee - implied) > 1e-6:
        raise ValueError("Inconsistent fees")
    fills = json.loads((directory / "lean_fills_raw.json").read_bytes())
    summary = {
        "directory": directory.name,
        "bars": stats["regular_hours_rows"],
        "absent": stats["missing_regular_minutes"],
        "held_at_removed_starts": exposed_minutes(fills, dropped, SYMBOL),
        **{
            k: metrics[k]
            for k in (
                "num_fills",
                "num_entry_fills",
                "num_partial_exits",
                "fees",
                "net_pnl",
                "quality_status",
                "comparison_evidence",
            )
        },
    }
    return summary, [[f[k] for k in FIELDS] for f in fills]


def timing_differences(original: list, masked: list) -> dict:
    """Compare roles and timestamps as multisets so one extra fill cannot shift all subsequent rows."""

    def times(rows: list) -> Counter:
        return Counter((row[FIELDS.index("role")], row[FIELDS.index("fill_ts_utc")]) for row in rows)

    a, b = times(original), times(masked)
    return {"original_only": sorted((a - b).elements()), "masked_only": sorted((b - a).elements())}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="Separate QBTS Parquet file")
    parser.add_argument("--halts", type=Path, required=True, help="Quant-Lodge trading halt CSV")
    args = parser.parse_args()
    base = reference_config("breakout")
    start, end = base.period.start_date, base.period.end_date
    original = base.data.parquet_root
    grid = regular_minutes(start, end)
    digests = {"original": sha256_file(original / BAR_FILE)}
    reference_hash = sha256_file(args.reference)
    halt_hash = sha256_file(args.halts)
    raw = indexed_bars(pd.read_parquet(original / BAR_FILE), SYMBOL)
    reference = read_reference(args.reference, SYMBOL, start, end)
    halts = read_halts(args.halts, [SYMBOL])[SYMBOL]
    full, masked = paired_reference(raw, reference, grid, halts)
    dropped = full.index.difference(masked.index)
    if len(dropped) != 60 or len(grid) - len(full) != 74 or len(grid) != 40380:
        raise ValueError("Input coverage changed. Review the 2025 QBTS audit before replaying.")
    if sha256_file(args.reference) != reference_hash or sha256_file(args.halts) != halt_hash:
        raise ValueError("Comparison sources changed during preparation")

    output = OUTPUT / "sensitivity" / uuid4().hex
    output.mkdir(parents=True, exist_ok=False)
    print(output, flush=True)
    feeds = {"original": original}
    for name, frame in (("reference", full), ("masked", masked)):
        feeds[name] = output / name / "bars/1m"
        path = feeds[name] / BAR_FILE
        path.parent.mkdir(parents=True)
        frame.rename_axis("ts_utc").reset_index().assign(symbol=SYMBOL).to_parquet(path, index=False)
        digests[name] = sha256_file(path)
    report = {
        "scope": "diagnostic_only",
        "reference": str(args.reference.resolve()),
        "reference_sha256": reference_hash,
        "halts": str(args.halts.resolve()),
        "halts_sha256": halt_hash,
        "feed_sha256": digests,
        "removed_utc": [t.isoformat() for t in dropped],
        "fill_fields": FIELDS,
        "cases": {},
    }
    (output / "inputs.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    revisions = set()
    for case in ("breakout", "pivot"):
        summaries, executions = {}, {}
        for name, feed in feeds.items():
            summaries[name], executions[name] = run_case(case, name, feed, output, dropped, digests[name])
            evidence = summaries[name]["comparison_evidence"]
            revisions.add((evidence["source_sha256"], evidence["image"]))
            if not evidence["image"] or len(revisions) != 1:
                raise ValueError("Code or LEAN image changed")
        report["cases"][case] = {
            "runs": summaries,
            "same_fills_with_and_without_60_minutes": executions["reference"] == executions["masked"],
            "same_fills_across_sources_on_common_minutes": executions["original"] == executions["masked"],
            "different_times_on_common_minutes": timing_differences(executions["original"], executions["masked"]),
        }
    (output / "comparison.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(output / "comparison.json")


if __name__ == "__main__":
    main()
