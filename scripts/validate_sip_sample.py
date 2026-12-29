"""WP16 paired diagnostic. Materialize two temporary feeds without modifying any source file."""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from itertools import combinations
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
    from .audit_sip import FIELDS, QBTS_OPEN, audit_minutes, records, utc
    from .validate_formation_sample import reconcile, verify_marks, verify_orders
    from .validate_reference import OUTPUT, ROOT, reference_config
else:
    from audit_sip import FIELDS, QBTS_OPEN, audit_minutes, records, utc
    from validate_formation_sample import reconcile, verify_marks, verify_orders
    from validate_reference import OUTPUT, ROOT, reference_config

SYMBOLS = ["AAPL", "NVDA", "QBTS", "TSLA"]
START, END = date(2025, 1, 1), date(2025, 7, 31)
FACTORS = ("opening", "nvda", "other")
NVDA_GAPS = pd.date_range("2025-03-31T13:35Z", periods=5, freq="min")


def factor_groups(sample):
    """Partition the reviewed timestamps before inspecting any portfolio result."""
    keys = list(zip(sample.Symbol, sample.Beginn_UTC, strict=True))
    opening = {("QBTS", QBTS_OPEN)}
    nvda = {("NVDA", stamp) for stamp in NVDA_GAPS}
    if len(set(keys)) != len(keys) or not (opening | nvda) <= set(keys):
        raise ValueError("Missing or duplicate WP16 intervention")
    gaps = sample[sample.Symbol.eq("NVDA") & sample.Befund.eq("Lücke")]
    if set(gaps.Beginn_UTC) != set(NVDA_GAPS):
        raise ValueError("Unexpected NVDA gaps")
    return {"opening": opening, "nvda": nvda, "other": set(keys) - opening - nvda}


def variants():
    return {
        "probe": (),
        **{"_".join(combo): combo for size in (1, 2) for combo in combinations(FACTORS, size)},
        "sip_sample": FACTORS,
    }


def interventions(symbol, pair, groups):
    """Change only selected keys, including insertion of previously absent minutes."""
    baseline, full = pair["probe"], pair["sip_sample"]
    indices = {name: [t for s, t in keys if s == symbol] for name, keys in groups.items()}
    if not baseline.index.isin(full.index).all():
        raise ValueError("SIP sample dropped original minutes")
    for name, factors in variants().items():
        times = [t for key in factors for t in indices[key]]
        patch = full.loc[times]
        frame = pd.concat([baseline.loc[~baseline.index.isin(times)], patch]).sort_index()
        if name == "sip_sample":
            if not frame.equals(full):
                raise ValueError("Unreviewed SIP change")
            # Concatenation can upcast microsecond timestamps to nanoseconds.
            # Preserve the original endpoint, including its Parquet representation.
            frame = full
        yield name, frame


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
    a, b = (Counter(tuple(row[k] for k in keys) for row in records) for records in (first, second))
    return dict(fields=keys, probe_only=list((a - b).elements()), sip_only=list((b - a).elements()))


def compare(first, second):
    (base, a1, d1), (test, a2, d2) = first, second
    signals = ["symbol", "role", "signal_ts_utc", "exit_reason"]

    def rejections(decisions):
        for decision in decisions:
            for event in decision["rejection_events"]:
                yield {"candidate_key": decision["candidate_key"], **event}

    return dict(
        runs=[base, test],
        delta_net=test["net"] - base["net"],
        decisions=difference(d1, d2, ["symbol", "trade_day", "entry_stage", "status", "final_reason_code"]),
        rejections=difference(rejections(d1), rejections(d2), ["candidate_key", "event_ts_utc", "reason_code"]),
        signals=difference(a1, a2, signals),
        initial_stops=difference(
            (f for f in a1 if f["role"] == "entry"),
            (f for f in a2 if f["role"] == "entry"),
            ["setup_lot_id", "stop_price"],
        ),
        stops=difference(a1, a2, signals + ["stop_price"]),
        fills=difference(a1, a2, signals + ["fill_ts_utc", "fill_quantity", "fill_price", "fee"]),
    )


def contrasts(results):
    """Compare each factor off/on while holding the other two fixed in all four settings."""
    by_group = {frozenset(factors): name for name, factors in variants().items()}
    for group, before in by_group.items():
        for factor in FACTORS:
            if factor not in group:
                after = by_group[group | {factor}]
                yield dict(factor=factor, before=before, after=after, **compare(results[before], results[after]))


def simulate_feed(task):
    root, feed, digests, days = task
    # One process owns this feed's cache. Never replace a ZIP while LEAN reads it.
    return {case: simulate(root, case, feed, digests, days) for case in ("breakout", "pivot")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("minutes", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("halts", type=Path)
    parser.add_argument("--isolate", action="store_true", help="Run all eight combinations of three WP16 changes")
    parser.add_argument("--jobs", type=int, default=1, choices=range(1, 9))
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
    groups = factor_groups(sample) if a.isolate else None
    digests = {}
    for symbol in SYMBOLS:
        bars = indexed_bars(raw[raw.symbol.eq(symbol)], symbol)
        sip = {ts: [r[k] for k in "ohlcv"] for s, ts, r in records(pages, "bars") if s == symbol}
        pair = paired_bars(bars, grid, sample[sample.Symbol.eq(symbol)], sip, halts[symbol])
        for name, frame in interventions(symbol, pair, groups) if groups else pair.items():
            path = root / name / "bars/1m" / f"symbol={symbol}" / "year=2025.parquet"
            path.parent.mkdir(parents=True, exist_ok=False)
            frame.rename_axis("ts_utc").reset_index().assign(symbol=symbol).to_parquet(path, index=False)
            digests.setdefault(name, {})[symbol] = sha256_file(path)
    if any(sha256_file(Path(p)) != h for p, h in hashes.items()):
        raise ValueError("Input changed during preparation")
    report = dict(scope="diagnostic_only", sources=hashes, months=inputs, feeds=digests, cases={})
    if groups:
        report["interventions"] = {name: [(s, t.isoformat()) for s, t in sorted(keys)] for name, keys in groups.items()}
        report["variants"] = variants()
    report["script_sha256"] = sha256_file(Path(__file__))
    (root / "inputs.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    tasks = [(root, name, d, days) for name, d in digests.items()]
    if a.jobs == 1:
        runs = list(map(simulate_feed, tasks))
    else:
        with ProcessPoolExecutor(max_workers=a.jobs) as pool:
            runs = list(pool.map(simulate_feed, tasks))
    revisions = set()
    for case in ("breakout", "pivot"):
        results = {name: run[case] for name, run in zip(digests, runs, strict=True)}
        for summary, _, _ in results.values():
            evidence = summary["evidence"]
            revisions.add((evidence["revision"], evidence["source_sha256"], evidence["image"]))
            if len(revisions) != 1 or not evidence["image"]:
                raise ValueError("Different or missing execution evidence")
        report["cases"][case] = compare(results["probe"], results["sip_sample"])
        if groups:
            report["cases"][case]["contrasts"] = list(contrasts(results))
    (root / "comparison.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(root / "comparison.json")


if __name__ == "__main__":
    main()
