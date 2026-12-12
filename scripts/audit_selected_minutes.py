"""Audit raw minutes against the NY calendar, optional trading halts and a second feed."""

import argparse
import json
from datetime import date
from pathlib import Path

from backtester.analysis.minute_audit import audit_symbol, indexed_bars, read_halts, read_reference, regular_minutes
from backtester.engine.selected_minutes import read_selected_minutes, selected_symbols, sha256_file
from backtester.paths import DATA_ROOT

OUTPUT = Path(__file__).resolve().parents[1] / "outputs" / "validation"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", nargs="+", required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--halts", type=Path, help="Quant-Lodge annual trading halt CSV")
    parser.add_argument("--reference", type=Path, help="Directory of <SYMBOL>.parquet with ts, symbol and OHLCV")
    parser.add_argument("--output", type=Path, required=True, help="New JSON file below outputs/validation")
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(OUTPUT.resolve()) or output.is_relative_to(DATA_ROOT.resolve()):
        parser.error("Keep the report in outputs/validation, separate from market data")
    if output.exists():
        raise FileExistsError(output)
    symbols = selected_symbols(args.symbols, args.start, args.end)
    grid = regular_minutes(args.start, args.end)
    halt_hash = sha256_file(args.halts) if args.halts else None
    halts = read_halts(args.halts, symbols) if args.halts else {}
    raw, inputs = read_selected_minutes(symbols, args.start, args.end)
    report = {
        "scope": "diagnostic_only",
        "start": args.start.isoformat(),
        "end": args.end.isoformat(),
        "expected_sessions": len(set(grid.date)),
        "inputs": inputs,
        "symbols": {},
    }
    if args.halts:
        if halt_hash != sha256_file(args.halts):
            raise ValueError("Halt archive changed during audit")
        inputs.append({"path": str(args.halts.resolve()), "sha256": halt_hash})
    for symbol in symbols:
        reference = None
        if args.reference:
            path = args.reference / f"{symbol}.parquet"
            digest = sha256_file(path)
            reference = read_reference(path, symbol, args.start, args.end)
            if digest != sha256_file(path):
                raise ValueError(f"Reference changed during audit: {path}")
            inputs.append({"path": str(path.resolve()), "sha256": digest})
        bars = indexed_bars(raw.loc[raw.symbol.eq(symbol)], symbol)
        result = audit_symbol(bars, grid, halts.get(symbol, []), reference)
        report["symbols"][symbol] = result
        print(symbol, {k: v for k, v in result.items() if k not in {"conflicts", "intervals"}})
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as dest:
        json.dump(report, dest, indent=2, allow_nan=False)
    print(output)


if __name__ == "__main__":
    main()
