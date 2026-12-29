"""WP16 paired diagnostic. Materialize two temporary feeds without modifying any source file."""

import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path
from uuid import uuid4

import pandas as pd

from backtester.analysis.minute_audit import OHLCV, indexed_bars, read_halts, regular_minutes
from backtester.config import RunConfig
from backtester.engine.runner import run_pipeline
from backtester.engine.selected_minutes import read_selected_minutes, sha256_file
from backtester.engine.split_adjustments import load_split_events
from backtester.paths import SPLIT_EVENTS_FILE

if __package__:
    from .audit_sip import FIELDS, audit_minutes, records, utc
    from .validate_formation_sample import reconcile, verify_marks, verify_orders
    from .validate_reference import OUTPUT, ROOT, reference_config
else:
    from audit_sip import FIELDS, audit_minutes, records, utc
    from validate_formation_sample import reconcile, verify_marks, verify_orders
    from validate_reference import OUTPUT, ROOT, reference_config

SYMBOLS = ["AAPL", "NVDA", "QBTS", "TSLA"]
START, END = date(2025, 1, 1), date(2025, 7, 31)


def paired_bars(raw, grid, sample, sip, halts):
    """First and last of conflicting records are hypotheses in the report, not observed ordering."""
    reviewed = sample.set_index("Beginn_UTC")
    if not reviewed.index.is_unique or not reviewed.index.isin(grid).all():
        raise ValueError("Invalid reference timestamps")
    data = raw.loc[raw.index.isin(grid)]
    conflicts = data.index[data.index.duplicated()].unique()
    if set(conflicts) != set(reviewed.index[reviewed.Befund == "Konflikt"]):
        raise ValueError("Unmatched raw conflicts")
    missing = grid.difference(data.index)
    paused = set()
    for halt in halts:
        paused.update(grid[(grid >= halt.start) & (grid + pd.Timedelta(minutes=1) <= halt.resume)])
    gaps = set(reviewed.index[reviewed.Befund == "Lücke"])
    if set(missing) != gaps | paused or gaps & paused:
        raise ValueError("Unmatched missing or halted minutes")
    primary = data[~data.index.duplicated()].copy()
    for ts, row in reviewed.iterrows():
        if ts in gaps:
            continue
        original = data.loc[[ts]]
        candidate = pd.Series([row["Primärprobe_" + f] for f in FIELDS], index=OHLCV, dtype=float)
        if (
            candidate.open not in original.open.values
            or candidate.close not in original.close.values
            or candidate.high != original.high.max()
            or candidate.low != original.low.min()
            or candidate.volume != original.volume.sum()
        ):
            raise ValueError(f"Primary probe disagrees with raw candidates at {ts}")
        primary.loc[ts] = candidate
    changed = primary.reindex(grid.difference(pd.DatetimeIndex(sorted(paused), tz="UTC")))
    for ts in reviewed.index:
        changed.loc[ts] = sip[ts]
    return {"probe": primary, "sip_sample": changed}


def simulate(root, case, feed, digests, days):
    conf = reference_config(case).model_dump()
    conf["run_name"] = f"wp16_{case}_{feed}"
    conf["period"].update(start_date=START, end_date=END)
    conf["universe"]["tickers"] = SYMBOLS
    conf["data"].update(parquet_root=root / feed / "bars/1m", cache_root=root / "cache" / feed)
    conf["output"]["dir"] = root / "runs"
    result = run_pipeline(RunConfig.model_validate(conf), repo_root=ROOT)
    folder = result.run_dir
    print(folder, flush=True)
    if result.status != "ok" or len(result.stages) != 5 or any(s.status != "ok" for s in result.stages):
        raise ValueError(result.error or "Incomplete LEAN run")

    def read(name):
        return json.loads((folder / f"{name}.json").read_bytes())

    debug = read("lean_runtime_debug")
    manifest = read("run_manifest")
    check = manifest["data_check"]
    metrics = result.metrics
    if (
        debug["daily_bars"] != len(days) * len(SYMBOLS)
        or debug["precomputed_indicator_hits"]
        or debug["precomputed_indicator_load_errors"]
        or debug["lean_positions_end"]
        or read("open_lots")
        or metrics["equity_dates"] != days
        or metrics["portfolio_status"] != "complete"
        or metrics["quality_status"] != "restricted"
        or sorted(i["sha256"] for i in read("data_quality")["inputs"]) != sorted(digests.values())
        or any(
            check["symbols"][s]["unreadable_years"] or check["symbols"][s]["last_bar_utc"][:10] != days[-1]
            for s in SYMBOLS
        )
    ):
        raise ValueError("Invalid diagnostic evidence")
    fills = read("lean_fills_raw")
    verify_orders(fills, read("lean_order_intents"), read("lean_order_events_raw"), check)
    verify_marks(folder, fills, metrics)
    if any(abs(raw - matched) > 1e-6 for raw, matched in reconcile(folder).values()):
        raise ValueError("Fees do not reconcile")
    return (
        dict(
            directory=folder.name,
            evidence=manifest["execution_evidence"],
            net=metrics["net_pnl"],
            fills=len(fills),
            buys=metrics["num_entry_fills"],
        ),
        fills,
        read("setup_decisions"),
    )


def difference(first, second, keys):
    a, b = (Counter(tuple(row.get(k) for k in keys) for row in records) for records in (first, second))
    return dict(fields=keys, probe_only=list((a - b).elements()), sip_only=list((b - a).elements()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("minutes", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("halts", type=Path)
    a = parser.parse_args()
    hashes = {str(p): sha256_file(p) for p in (a.minutes, a.cache, a.halts, SPLIT_EVENTS_FILE)}
    sample = pd.read_csv(a.minutes, sep=";", decimal=",", encoding="utf-8-sig")
    sample["Beginn_UTC"] = sample.Beginn_UTC.map(utc)
    pages = json.loads(a.cache.read_bytes())
    audit, _ = audit_minutes(sample, pages)
    if (
        len(audit) != 181
        or sorted(sample.Symbol.unique()) != SYMBOLS
        or not audit.present.all()
        or audit.reported_ohlcv.sum() != 181
    ):
        raise ValueError("Incomplete verified WP16 snapshot")
    changes = load_split_events(SPLIT_EVENTS_FILE, tickers=set(SYMBOLS), end_date=END)
    if any(s.ex_date >= START for rows in changes.values() for s in rows):
        raise ValueError("Split inside raw diagnostic period")
    grid = regular_minutes(START, END)
    days = sorted(set(grid.strftime("%Y-%m-%d")))
    halts = read_halts(a.halts, SYMBOLS)
    raw, inputs = read_selected_minutes(SYMBOLS, START, END)
    root = OUTPUT / "sip-sensitivity" / uuid4().hex
    print(root, flush=True)
    digests = {"probe": {}, "sip_sample": {}}
    for symbol in SYMBOLS:
        bars = indexed_bars(raw[raw.symbol.eq(symbol)], symbol)
        sip = {ts: [r[k] for k in "ohlcv"] for s, ts, r in records(pages, "bars") if s == symbol}
        for name, frame in paired_bars(bars, grid, sample[sample.Symbol.eq(symbol)], sip, halts[symbol]).items():
            path = root / name / "bars/1m" / f"symbol={symbol}" / "year=2025.parquet"
            path.parent.mkdir(parents=True, exist_ok=False)
            frame.rename_axis("ts_utc").reset_index().assign(symbol=symbol).to_parquet(path, index=False)
            digests[name][symbol] = sha256_file(path)
    if any(sha256_file(Path(p)) != h for p, h in hashes.items()):
        raise ValueError("Input changed during preparation")
    report = dict(scope="diagnostic_only", sources=hashes, months=inputs, feeds=digests, cases={})
    (root / "inputs.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    revisions = set()
    for case in ("breakout", "pivot"):
        results = [simulate(root, case, name, d, days) for name, d in digests.items()]
        for summary, _, _ in results:
            evidence = summary["evidence"]
            revisions.add((evidence["revision"], evidence["source_sha256"], evidence["image"]))
            if len(revisions) != 1 or not evidence["image"]:
                raise ValueError("Different or missing execution evidence")
        (_, a1, d1), (_, a2, d2) = results
        signals = ["symbol", "role", "signal_ts_utc", "exit_reason"]
        report["cases"][case] = dict(
            runs=[x[0] for x in results],
            decisions=difference(d1, d2, ["symbol", "trade_day", "entry_stage", "status", "final_reason_code"]),
            signals=difference(a1, a2, signals),
            stops=difference(a1, a2, signals + ["stop_price"]),
            fills=difference(a1, a2, signals + ["fill_ts_utc", "fill_quantity", "fill_price", "fee"]),
        )
    (root / "comparison.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(root / "comparison.json")


if __name__ == "__main__":
    main()
