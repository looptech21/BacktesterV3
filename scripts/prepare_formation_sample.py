"""Prepare a common, fixed-list minute sample for the WP13 formation controls."""

import argparse
import json
from datetime import date
from pathlib import Path

from backtester.analysis.market_data import history_dates, setup_history_sessions
from backtester.analysis.minute_audit import indexed_bars, regular_minutes
from backtester.analysis.reference_windows import reference_settings
from backtester.engine.selected_minutes import prepare_selected_minutes, read_selected_minutes, sha256_file
from backtester.engine.split_adjustments import load_split_events
from backtester.paths import SPLIT_EVENTS_FILE

# First 32 from WP7. Additional names fixed before inspecting the periods.
SYMBOLS = """
AAPL NVDA TSLA QBTS AMD AMZN META MSFT GOOGL AVGO PLTR HOOD COIN MSTR SOFI RBLX
IONQ RGTI SMCI APP ARM MARA AFRM HIMS CVNA RKLB ASTS BBAI FSLR UPST GME INTC
UBER DKNG SMR MU NET SNOW SHOP TTD ROKU PANW CRWD DDOG RIVN LCID NIO TSM
NFLX ORCL IBM QCOM DELL BA CAT JPM BAC GS XOM CVX PFE WMT DIS NKE
""".split()  # noqa: SIM905


def coverage(data, grid, splits, start):
    """Classify completeness independently of prices, entries and subsequent returns."""
    counts = {}
    groups = {s: rows for s, rows in data.loc[data.is_rth].groupby("symbol")}
    for symbol in SYMBOLS:
        if any(event.ex_date >= start for event in splits.get(symbol, [])):
            counts[symbol] = "split"
        elif symbol not in groups:
            counts[symbol] = "absent"
        else:
            try:
                bars = indexed_bars(groups[symbol].drop_duplicates(), symbol)
            except ValueError:
                counts[symbol] = "invalid"
                continue
            if not bars.index.is_unique:
                counts[symbol] = "conflict"
            elif not bars.index.equals(grid):
                counts[symbol] = "incomplete"
            else:
                counts[symbol] = "complete"
    return counts


def prepare(start, end, output):
    if output.exists():
        raise FileExistsError(output)
    required = setup_history_sessions(reference_settings("breakout", "wp9"))
    prior = history_dates(start, required)
    if len(prior) != required or start > end:
        raise ValueError("Missing common lookback or invalid dates")
    grid = regular_minutes(prior[0], end)
    data, inputs = read_selected_minutes(SYMBOLS, prior[0], end)
    digest = sha256_file(SPLIT_EVENTS_FILE)
    splits = load_split_events(SPLIT_EVENTS_FILE, tickers=set(SYMBOLS), end_date=end)
    counts = coverage(data, grid, splits, prior[0])
    selected = [s for s in SYMBOLS if counts[s] == "complete"]
    print(start, end, len(selected), selected, flush=True)
    report = dict(
        start=start,
        end=end,
        history_start=prior[0],
        history=required,
        status=counts,
        inputs=inputs,
        split_events_sha256=digest,
    )
    if selected:
        manifest = prepare_selected_minutes(symbols=selected, start=prior[0], end=end, output=output, rth_only=True)
        if [i["sha256"] for i in inputs] != [i["sha256"] for i in manifest["inputs"]] or manifest[
            "split_events_sha256"
        ] != digest:
            raise ValueError("Data changed between coverage check and extraction")
    else:
        output.mkdir(parents=True)
    with (output / "coverage.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, default=str)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    prepare(args.start, args.end, args.output)
