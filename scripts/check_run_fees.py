"""Read-only check of fee totals for fully closed, long-only BacktesterV3 runs."""

import argparse
import json
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path


def reconcile(run_dir: Path) -> dict[str, tuple[Decimal, Decimal]]:
    """Return raw and implied fees per symbol without invoking the matcher."""

    def read(name: str):
        return json.loads((run_dir / name).read_text(encoding="utf-8"), parse_float=Decimal)

    manifest = read("run_manifest.json")
    stages = manifest["stages"]
    if manifest["status"] != "ok" or any(stage["status"] != "ok" for stage in stages):
        raise ValueError("run failed or skipped a stage")
    if [s["stage"] for s in stages] != ["convert", "lean", "parse", "match", "metrics"]:
        raise ValueError("incomplete pipeline")
    match = stages[3]["detail"]
    if match["num_open_lots_end"] != 0 or match["violations_count"] != 0:
        raise ValueError("open positions or matching violations cannot be ruled out")

    fills = read("lean_fills_raw.json")
    trades = read("trades.json")
    if not fills or not trades:
        raise ValueError("no completed round trip to check")
    if len(fills) != match["num_fills"] or len(trades) != match["num_closed_trades"]:
        raise ValueError("artifact counts disagree with the manifest")

    raw = defaultdict(Decimal)
    implied = defaultdict(Decimal)
    bought, sold, matched = Counter(), Counter(), Counter()

    def checked_symbol(record):
        if not manifest["experiment_id"] or record["experiment_id"] != manifest["experiment_id"]:
            raise ValueError("missing or inconsistent experiment ID")
        if not isinstance(record["symbol"], str) or not record["symbol"].strip() or record["qty"] <= 0:
            raise ValueError("invalid symbol or quantity")
        return record["symbol"]

    for fill in fills:
        symbol = checked_symbol(fill)
        if (fill["role"], fill["side"]) == ("entry", "BUY"):
            bought[symbol] += fill["qty"]
        elif (fill["role"], fill["side"]) == ("exit", "SELL"):
            sold[symbol] += fill["qty"]
        else:
            raise ValueError("unsupported order direction")
        raw[symbol] += fill["fee"]

    for trade in trades:
        symbol = checked_symbol(trade)
        matched[symbol] += trade["qty"]
        implied[symbol] += trade["pnl_gross"] - trade["pnl_net"]
    if bought != sold or bought != matched:
        raise ValueError("entry, exit and matched quantities differ by symbol")
    if not all(value.is_finite() for value in (*raw.values(), *implied.values())):
        raise ValueError("non-finite amounts")
    return {symbol: (raw[symbol], implied[symbol]) for symbol in sorted(raw)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    try:
        amounts = reconcile(args.run_dir)
    except (OSError, KeyError, TypeError, ValueError, InvalidOperation) as exc:
        print(f"INCONCLUSIVE  {exc}")
        return 2

    failures = 0
    for symbol, (raw, implied) in amounts.items():
        delta = implied - raw
        if abs(delta) > Decimal("0.000001"):  # allow floating-point noise in exported PnL
            print(f"MISMATCH  {symbol}  fills={raw:.6f}  gross-net={implied:.6f}  delta={delta:+.6f}")
            failures += 1
    print(f"Fee totals checked for {len(amounts)} symbol(s), {failures} mismatch(es).")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
