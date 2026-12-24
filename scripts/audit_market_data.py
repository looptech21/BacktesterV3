"""Check a run config or reproduce the local fixed-list data audit without Docker."""

import argparse
from datetime import date
from pathlib import Path
from uuid import uuid4

import pandas as pd

from backtester.analysis.market_data import coverage_by_day, coverage_csv, history_dates
from backtester.analysis.minute_audit import (
    OHLCV,
    audit_symbol,
    indexed_bars,
    read_halts,
    read_reference,
    regular_minutes,
)
from backtester.analysis.sessions import us_equity_sessions
from backtester.config import RunConfig, load_run_config
from backtester.engine.market_check import check_market_data
from backtester.engine.selected_minutes import read_selected_minutes, selected_symbols, sha256_file
from backtester.engine.split_adjustments import load_split_events
from backtester.io_utils import write_json
from backtester.paths import DATA_ROOT, FROZEN_DATASET_ROOT, SPLIT_EVENTS_FILE

OUTPUT = Path(__file__).resolve().parents[1] / "outputs/validation"
SYMBOLS = ["AAPL", "NVDA", "TSLA", "QBTS"]


def save(directory: Path, name: str, report: dict) -> None:
    write_json(directory / f"{name}.json", report)
    (directory / f"{name}.csv").write_text(coverage_csv(report["symbols"]), encoding="utf-8")
    print(name, report["status"], *report.get("errors", []), *report.get("warnings", []), flush=True)


def compare_five_minutes(raw: pd.DataFrame, prepared: pd.DataFrame, grid: pd.DatetimeIndex) -> dict:
    """Compare only complete, unambiguous groups on the same price basis."""
    unique = raw.reset_index(names="ts").drop_duplicates().set_index("ts")
    clean = unique.loc[~unique.index.duplicated(keep=False)].reindex(grid)
    groups = clean.groupby(clean.index.floor("5min"))
    combined = groups.agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    complete = combined.loc[groups["close"].count() == 5]
    common = complete.index.intersection(prepared.index)
    equal = complete.loc[common].round(4).eq(prepared.loc[common].round(4))
    return {
        "complete_raw_groups": len(complete),
        "excluded_groups": len(combined) - len(complete),
        "missing_prepared": [t.isoformat() for t in complete.index.difference(prepared.index)],
        "common": len(common),
        "different": {key: int((~equal[key]).sum()) for key in OHLCV},
        "mismatch_utc": [t.isoformat() for t in common[~equal.all(axis=1)]],
    }


def raw_audit(symbols, start, end, reference, halts_file) -> dict:
    grid = regular_minutes(start, end)
    frame, inputs = read_selected_minutes(symbols, start, end)
    halts = read_halts(halts_file, symbols) if halts_file else {}
    if halts_file:
        inputs.append({"path": str(halts_file.resolve()), "sha256": sha256_file(halts_file)})
    splits = load_split_events(SPLIT_EVENTS_FILE, tickers=set(symbols), end_date=max(end, date(2025, 7, 31)))
    inputs.append({"path": str(SPLIT_EVENTS_FILE.resolve()), "sha256": sha256_file(SPLIT_EVENTS_FILE)})
    report = {"start": str(start), "end": str(end), "inputs": inputs, "symbols": {}, "status": "diagnostic_only"}
    for sym in symbols:
        rows = frame.loc[frame.symbol.eq(sym)]
        raw = indexed_bars(rows, sym)
        ref = None
        path = reference / f"{sym}.parquet" if reference else None
        if path and path.is_file():
            ref = read_reference(path, sym, start, end)
            inputs.append({"path": str(path.resolve()), "sha256": sha256_file(path)})
        info = audit_symbol(raw, grid, halts.get(sym, []), ref)
        report["symbols"][sym] = info
        info["split_events"] = [
            {"date": str(event.ex_date), "factor": event.ratio_new_over_old}
            for event in splits.get(sym, [])
            if start <= event.ex_date <= end
        ]
        info["first_utc"] = raw.index.min().isoformat() if len(raw) else None
        info["last_utc"] = raw.index.max().isoformat() if len(raw) else None
        info["days"] = coverage_by_day(
            raw.tz_convert("America/New_York"), us_equity_sessions(start, end), 1, halts.get(sym, [])
        )
        for day in info["days"]:
            day["conflicts"] = sum(c["start_ny"].startswith(day["date"]) for c in info["conflicts"])
        if start.year == end.year == 2025 and not any(
            start <= split.ex_date <= date(2025, 7, 31) for split in splits.get(sym, [])
        ):
            path = FROZEN_DATASET_ROOT / "bars/5m" / f"symbol={sym}" / "year=2025.parquet"
            if path.exists():
                inputs.append({"path": str(path.resolve()), "sha256": sha256_file(path)})
                prepared = indexed_bars(pd.read_parquet(path), sym)
                info["prepared_5m"] = compare_five_minutes(raw, prepared, grid)
        print(sym, "missing", info["missing_by_reason"], "conflicts", len(info["conflicts"]), flush=True)
    return report


def pilot_coverage(report: dict) -> list[dict]:
    """Assess the complete pilot including lookback, without selecting a duplicate price."""
    first, last = date(2025, 6, 3), "2025-07-30"
    result = []
    for symbol, info in report["symbols"].items():
        for setup, count in (("breakout", 103), ("pivot", 63), ("both", 103)):
            start = str(history_dates(first, count)[0])
            rows = [r for r in info["days"] if start <= r["date"] <= last]
            unresolved = sum(r["unresolved_minutes"] for r in rows)
            conflicts = [
                c["start_ny"] for c in info["conflicts"] if c["regular"] and start <= c["start_ny"][:10] <= last
            ]
            splits = [event for event in info["split_events"] if start <= event["date"] <= last]
            if len(rows) != count + 40 or splits or conflicts or any(r["halt_conflicts"] for r in rows):
                status = "blocked"
            elif unresolved:
                status = "diagnostic_only"
            else:
                status = "candidate"
            result.append(
                {
                    "symbol": symbol,
                    "strategy": setup,
                    "data_start": start,
                    "evaluation_start": str(first),
                    "end": last,
                    "rth_conflicts": conflicts,
                    "unresolved_minutes": unresolved,
                    "halts": sum(r["halt_minutes"] for r in rows),
                    "split_events": splits,
                    "status": status,
                }
            )
    return result


def suite(directory: Path, reference: Path | None, halts: Path | None) -> None:
    for sym in SYMBOLS:
        root = FROZEN_DATASET_ROOT / "bars/5m"
        years = sorted((root / f"symbol={sym}").glob("year=*.parquet"))
        first = years[0].stem.split("=")[1] if years else "2018"
        config = RunConfig.model_validate(
            {
                "data": {"parquet_root": root, "halts_file": halts},
                "universe": {"tickers": [sym]},
                "period": {"start_date": f"{first}-01-01", "end_date": "2025-07-31"},
                "setups": {s: {"entry_ladder_minutes": [5, 60]} for s in ("common_breakout", "episodic_pivot")},
            }
        )
        save(directory, f"prepared_{sym}", check_market_data(config))
    for start, end in [
        ("2023-03-27", "2023-03-30"),
        ("2024-11-13", "2024-11-13"),
        ("2025-01-01", "2025-07-31"),
        ("2025-03-01", "2025-07-31"),
    ]:
        result = raw_audit(SYMBOLS, date.fromisoformat(start), date.fromisoformat(end), reference, halts)
        save(directory, f"raw_{start}", result)
        if start == "2025-01-01":
            write_json(directory / "pilot_coverage.json", pilot_coverage(result))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--config", type=Path, help="RunConfig YAML or JSON. Uses the same gate as Design.")
    source.add_argument("--reference-suite", action="store_true", help="Audit local prepared and raw samples")
    source.add_argument("--raw", nargs="+", metavar="TICKER")
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--reference", type=Path, help="Directory with separate <symbol>.parquet files")
    parser.add_argument("--halts", type=Path)
    parser.add_argument("--output", type=Path, help="New directory below outputs/validation")
    args = parser.parse_args()
    directory = (args.output or OUTPUT / "audit" / uuid4().hex).resolve()
    if not directory.is_relative_to(OUTPUT.resolve()) or directory.is_relative_to(DATA_ROOT.resolve()):
        parser.error("Use a new report directory under outputs/validation")
    if args.raw and (not args.start or not args.end):
        parser.error("Specify --start and --end for raw minutes")
    if args.config and (args.halts or args.reference or args.start or args.end):
        parser.error("Set the period and data.halts_file in the run configuration")
    directory.mkdir(parents=True, exist_ok=False)
    print(directory, flush=True)
    if args.config:
        report = check_market_data(load_run_config(args.config))
        save(directory, "preflight", report)
        return 2 if report["errors"] else 0
    if args.raw:
        symbols = selected_symbols(args.raw, args.start, args.end)
        save(directory, "raw", raw_audit(symbols, args.start, args.end, args.reference, args.halts))
    else:
        default_halts = OUTPUT / "qbts-halts-2025.csv"
        suite(
            directory,
            args.reference or OUTPUT / "syncster-eff0dac5",
            args.halts or (default_halts if default_halts.exists() else None),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
