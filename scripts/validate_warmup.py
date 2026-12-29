"""Fixed-list pilot on local, split-free, regular-session minute extracts."""

import argparse
import json
from datetime import date
from pathlib import Path
from uuid import uuid4

from backtester.analysis.market_data import history_dates, history_sessions
from backtester.analysis.minute_audit import NY, read_reference, regular_minutes
from backtester.analysis.reference_windows import reference_settings
from backtester.analysis.sessions import us_equity_sessions
from backtester.config import RunConfig
from backtester.engine.runner import run_pipeline
from backtester.engine.selected_minutes import selected_symbols, sha256_file
from backtester.engine.split_adjustments import load_split_events
from backtester.io_utils import write_json
from backtester.paths import SPLIT_EVENTS_FILE

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "validation"


def prepare_reference(source: Path, config: RunConfig) -> None:
    """Keep the entire comparison feed isolated. Never patch the monthly source."""
    (symbol,) = config.universe.tickers
    end = config.period.end_date
    prior = history_dates(config.period.start_date, history_sessions(config))
    if len(prior) != history_sessions(config) or config.data.quality_mode != "diagnostic":
        raise ValueError("Reference feeds require a full diagnostic lookback")
    start = prior[0]
    split_events = load_split_events(SPLIT_EVENTS_FILE, tickers={symbol}, end_date=end)
    if any(e.ex_date >= start for e in split_events.get(symbol, [])):
        raise ValueError("Split inside reference period")
    digest = sha256_file(source)
    reference = read_reference(source, symbol, start, end)
    grid = regular_minutes(start, end)
    if sha256_file(source) != digest or not grid.isin(reference.index).all():
        raise ValueError("Reference changed or contains missing regular minutes")
    bars = reference.loc[grid].rename_axis("ts_utc").reset_index()
    bars["symbol"] = symbol
    bars["session_date"] = bars.ts_utc.dt.tz_convert(NY).dt.date
    bars["is_rth"] = True
    root = config.data.parquet_root.parent.parent
    if not root.is_relative_to(OUTPUT.resolve()):
        raise ValueError("Use a new private reference directory under outputs/validation")
    root.mkdir(exist_ok=False, parents=True)
    outputs = {}
    for year, rows in bars.groupby(bars.session_date.map(lambda d: d.year)):
        path = config.data.parquet_root / f"symbol={symbol}" / f"year={year}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        rows.to_parquet(path, index=False)
        outputs[str(path.relative_to(root))] = sha256_file(path)
    write_json(
        root / "reference.json",
        {
            "source": str(source.resolve()),
            "sha256": digest,
            "symbol": symbol,
            "start": start,
            "end": end,
            "rows": len(bars),
            "outputs": outputs,
            "scope": "diagnostic_only",
        },
    )


def pilot_config(
    feed: Path,
    symbol: str,
    setup: str,
    mode: str,
    halts: Path | None,
    start: date = date(2025, 6, 3),
    end: date = date(2025, 7, 30),
    variant: str = "reference",
    *,
    pivot_stop_multiple: float | None = None,
    pivot_trailing_days: int | None = None,
) -> RunConfig:
    name = f"pilot_{symbol}_{setup}_{mode}" + ("_wp9" if variant == "wp9" else "")
    settings = reference_settings(setup, variant).model_dump()
    if pivot_stop_multiple is not None or pivot_trailing_days is not None:
        if setup == "breakout":
            raise ValueError("Pivot controls require an enabled pivot")
        if pivot_stop_multiple is not None:
            settings["episodic_pivot"]["max_stop_multiple"] = pivot_stop_multiple
            name += f"_cap{pivot_stop_multiple:g}".replace(".", "p")
        if pivot_trailing_days is not None:
            settings["episodic_pivot"]["trailing_ma_days"] = pivot_trailing_days
            name += f"_sma{pivot_trailing_days}"
    return RunConfig.model_validate(
        {
            "run_name": name,
            "data": {
                "parquet_root": feed.resolve() / "bars/1m",
                "lean_feed_scope": "rth",
                "cache_root": OUTPUT / "cache" / "pilot",
                "quality_mode": mode,
                "halts_file": halts,
            },
            "universe": {"tickers": [symbol]},
            "period": {"start_date": start, "end_date": end, "warmup": True},
            "setups": settings,
            "runner": {"mode": "docker"},
            "output": {"dir": OUTPUT / "runs"},
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--feed", type=Path, help="Root of a prepared one-minute extract")
    sources.add_argument(
        "--reference-file", type=Path, help="Separate full per-symbol comparison file, diagnostic only"
    )
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--setup", choices=["pivot", "breakout", "both"], required=True)
    parser.add_argument("--mode", choices=["diagnostic", "acceptance"], default="diagnostic")
    parser.add_argument("--variant", choices=["reference", "wp9"], default="reference")
    parser.add_argument("--pivot-stop-multiple", type=float, choices=[1.0, 1.5])
    parser.add_argument("--pivot-trailing-days", type=int, choices=[10, 20])
    parser.add_argument("--breakout-trailing-days", type=int, choices=[10, 20])
    parser.add_argument("--partial-day", type=int, choices=[3, 5])
    parser.add_argument("--no-partial", action="store_true", help="Keep the full breakout lot until stop or trend exit")
    parser.add_argument("--breakeven-after-2r", action="store_true")
    parser.add_argument("--reentry-after-stop", action="store_true")
    parser.add_argument("--stop-mode", choices=["running_lod_at_entry", "dminus1_low", "dminus1_open"])
    parser.add_argument("--entry-window", type=int, choices=[1, 5, 30, 60], help="Use just this opening range")
    parser.add_argument("--breakout-level", choices=["opening", "base", "high_20"])
    parser.add_argument("--confirm-close", action="store_true")
    parser.add_argument(
        "--same-window", type=int, help="Compare the first N minutes to the same window on 20 prior days"
    )
    parser.add_argument("--fresh-cross", action="store_true")
    parser.add_argument("--max-position", type=float)
    parser.add_argument("--max-overnight", type=float)
    parser.add_argument("--reserve-costs", action="store_true")
    parser.add_argument("--listing-history", type=Path)
    parser.add_argument("--halts", type=Path)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 6, 3))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2025, 7, 30))
    args = parser.parse_args()
    (symbol,) = selected_symbols([args.symbol], args.start, args.end)
    feed = args.feed or OUTPUT / "reference" / uuid4().hex
    config = pilot_config(
        feed,
        symbol,
        args.setup,
        args.mode,
        args.halts,
        args.start,
        args.end,
        args.variant,
        pivot_stop_multiple=args.pivot_stop_multiple,
        pivot_trailing_days=args.pivot_trailing_days,
    )
    payload = config.model_dump()
    cb, ep = payload["setups"]["common_breakout"], payload["setups"]["episodic_pivot"]
    if args.breakout_level or args.confirm_close or args.breakout_trailing_days or args.partial_day or args.no_partial:
        if not cb["enabled"]:
            parser.error("Breakout options require an active breakout")
        if args.no_partial and args.partial_day:
            parser.error("A partial exit day requires enabled partial sales")
        cb["partial_exit_enabled"] = not args.no_partial
        cb.update(breakout_level_mode=args.breakout_level or "opening", confirm_close=args.confirm_close)
        if args.breakout_trailing_days:
            cb["trailing_ma_days"] = args.breakout_trailing_days
        if args.partial_day:
            cb["partial_exit_day"] = args.partial_day
    for setup in (cb, ep):
        if setup["enabled"]:
            setup["reentry_after_stop"] = args.reentry_after_stop
            setup["breakeven_after_2r"] = args.breakeven_after_2r
            if args.stop_mode:
                setup["stop_mode"] = args.stop_mode
            if args.entry_window:
                setup["entry_ladder_minutes"] = [args.entry_window]
    if args.same_window is not None or args.fresh_cross:
        if not ep["enabled"]:
            parser.error("Pivot options require an active pivot")
        ep["require_fresh_cross"] = args.fresh_cross
        if args.same_window is not None:
            ep.update(
                opening_volume_mode="window_end",
                opening_volume_basis="same_window",
                opening_volume_window_minutes=args.same_window,
            )
    payload["execution"].update(
        max_position_fraction=args.max_position,
        max_overnight_fraction=args.max_overnight,
        reserve_trading_costs=args.reserve_costs,
    )
    payload["data"]["listing_history_file"] = args.listing_history
    config = RunConfig.model_validate(payload)
    if args.reference_file:
        prepare_reference(args.reference_file, config)
    dates = [str(d) for d in us_equity_sessions(args.start, args.end)]
    result = run_pipeline(config, repo_root=ROOT)
    print(result.run_dir, flush=True)
    if result.status != "ok" or len(result.stages) != 5 or any(s.status != "ok" for s in result.stages):
        raise SystemExit(result.error or "Incomplete pipeline")
    debug = json.loads((result.run_dir / "lean_runtime_debug.json").read_bytes())
    required = history_sessions(config)
    if debug["warmup_sessions"] != {symbol: required} or debug["daily_bars"] != len(dates):
        raise SystemExit("Wrong prior history or daily bar count")
    if debug["precomputed_indicator_hits"] or debug["precomputed_indicator_load_errors"]:
        raise SystemExit("Unexpected use of daily indicators")
    metrics = result.metrics
    if metrics["equity_dates"] != dates or metrics["missing_source_sessions"] or metrics["missing_equity_sessions"]:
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
