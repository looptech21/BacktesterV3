"""Audit WP14 fills and summarize pre-registered contrasts. No parameter selection."""

import argparse
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from backtester.analysis.market_data import history_dates
from backtester.analysis.sessions import regular_close_minute
from backtester.engine.algorithm.exit_engine import regular_close_utc
from backtester.engine.algorithm.policies import limit_entry
from backtester.engine.selected_minutes import sha256_file
from backtester.engine.strategies.common_breakout import CommonBreakoutAdapter, CommonBreakoutParams
from backtester.engine.strategies.formation import HISTORY
from backtester.models import DailyScanContext
from backtester.paths import SPLIT_EVENTS_FILE

if __package__:
    from .run_filter_study import QUARTERS, ROOT, TICKERS, VARIANTS, audited, config_for, quarter_days
    from .study_filter_positions import COSTS, PERIODS
else:
    from run_filter_study import QUARTERS, ROOT, TICKERS, VARIANTS, audited, config_for, quarter_days
    from study_filter_positions import COSTS, PERIODS

NY = ZoneInfo("America/New_York")
CONTRASTS = VARIANTS[1:-2]


def load(path):
    return json.loads(path.read_bytes())


def local(stamp):
    ts = datetime.fromisoformat(stamp).astimezone(NY)
    return str(ts.date()), ts.hour * 60 + ts.minute


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bar_prices(folder, symbol, day):
    path = folder / "lean_data/equity/usa/minute" / symbol.lower() / f"{day.replace('-', '')}_trade.zip"
    with zipfile.ZipFile(path) as feed:
        (name,) = feed.namelist()
        lines = feed.read(name).splitlines()
    result = {}
    for line in lines:
        stamp, opening, high, low, close, _ = map(int, line.split(b","))
        result[stamp // 60000 + 1] = (opening / 10000, high / 10000, low / 10000, close / 10000)
    require(list(result) == list(range(575, regular_close_minute(date.fromisoformat(day)) + 1, 5)), path)
    return result


def check_legacy(folder, days, candidates):
    """Rebuild regular daily bars from ZIPs and run the unchanged WP9 adapter.

    Check every universe-qualified session, including failures. Do not reuse
    the WP14 evaluator or choose only successful bases.
    """
    adapter = CommonBreakoutAdapter(
        CommonBreakoutParams(
            ma_alignment_mode="rising_contact",
            ma_alignment_periods=[10, 20],
            entry_ladder_minutes=[5],
        )
    )
    history = load(folder / "data_quality.json")["preflight"]["history"]
    matches = 0
    for symbol, prior in history.items():
        require(
            [r["trading_day"] for r in prior] == [str(d) for d in history_dates(date.fromisoformat(days[0]), HISTORY)],
            "Unordered or incomplete warmup",
        )
        daily = list(prior)
        for day in days:
            path = folder / "lean_data/equity/usa/minute" / symbol.lower() / f"{day.replace('-', '')}_trade.zip"
            with zipfile.ZipFile(path) as feed:
                (name,) = feed.namelist()
                rows = [list(map(int, row.split(b","))) for row in feed.read(name).splitlines()]
            daily.append(
                dict(
                    trading_day=day,
                    open=rows[0][1] / 10000,
                    high=max(r[2] for r in rows) / 10000,
                    low=min(r[3] for r in rows) / 10000,
                    close=rows[-1][4] / 10000,
                    volume=sum(r[5] for r in rows),
                )
            )
        data = pd.DataFrame(daily).assign(ticker=symbol)
        for i, day in enumerate(days, HISTORY):
            key = symbol, day
            if key not in candidates:
                continue
            ctx = DailyScanContext(
                date.fromisoformat(day), regular_close_utc(date.fromisoformat(daily[i - 1]["trading_day"]))
            )
            original = adapter.compute_setups(data.iloc[i - HISTORY : i], ctx)
            actual = original[0].metadata["cons_len"] if original else None
            require(actual == candidates[key], f"Legacy WP9 length mismatch {key}")
            matches += 1
    require(len(candidates) == matches, "Missing legacy calculation")
    return matches


def audit_fills(folder, days, fills, orders, metrics, costs):
    """Match the execution candle, raw costs, cash, exposure and signal-time size."""
    inventory = Counter()
    cash = costs.initial_cash
    timeline = defaultdict(list)
    units = {f["order_id"]: f["share_factor"] for f in fills}
    for f in fills:
        timeline[local(f["fill_ts_utc"])].append(f)
    signals = defaultdict(list)
    for order in orders.values():
        if order["role"] == "entry":
            signals[local(order["signal_ts_utc"])].append(order)
    outside = delayed = below = high_below = cheap = 0
    peak = capital = 0.0
    close_weights = []
    for day, marked in zip(days, metrics["equity_curve"], strict=True):
        active = {s for s, q in inventory.items() if q}
        active.update(f["symbol"] for (d, _), group in timeline.items() if d == day for f in group)
        active.update(o["symbol"] for (d, _), group in signals.items() if d == day for o in group)
        bars = {s: bar_prices(folder, s, day) for s in active}
        for minute in range(575, regular_close_minute(date.fromisoformat(day)) + 1, 5):

            def value(bars=bars, minute=minute):
                return sum(bars[s][minute][-1] * q for s, q in inventory.items() if q)

            for o in signals.pop((day, minute), []):
                candle = bars[o["symbol"]]
                trigger = o["trigger_price"]
                sizing = max(candle[minute][-1], trigger)
                stop = min(row[2] for t, row in candle.items() if t <= minute)
                require(
                    candle[minute][1] > trigger >= candle[575][1]
                    and minute > 575
                    and o["stop_price"] == stop
                    and o["sizing_price"] == sizing,
                    f"Bad entry {o}",
                )
                cheap += candle[minute][-1] <= trigger
                bound = limit_entry(o["qty_requested"], units[o["order_id"]], sizing, stop, cash + value(), 0, costs)
                require(0 < o["qty"] <= bound, f"Size outside risk/capital limits {o}")
            for f in timeline.pop((day, minute), []):
                symbol = f["symbol"]
                opening, high, low, close = bars[symbol][minute]
                submitted = local(f["submit_ts_utc"])
                deferred = submitted[0] != day
                if deferred:
                    require(
                        submitted[1] == regular_close_minute(date.fromisoformat(submitted[0]))
                        and minute == 575
                        and days.index(day) == days.index(submitted[0]) + 1,
                        f"Bad delay {f}",
                    )
                signal = local(f["signal_ts_utc"])
                require(
                    submitted == (signal[0], signal[1] + 5)
                    or (
                        signal[1] == regular_close_minute(date.fromisoformat(signal[0]))
                        and submitted[1] == 575
                        and days.index(submitted[0]) == days.index(signal[0]) + 1
                    ),
                    f"Unexpected signal timing {f}",
                )
                side = 1 if f["role"] == "entry" else -1
                slip = close * costs.slippage_bps / 10000
                expected = (opening if deferred else close) + side * slip
                require(
                    abs(f["fill_price"] - expected) < 1e-6
                    and abs(f["slippage"] - slip * f["qty"]) < 1e-5
                    and abs(f["fee"] - max(costs.min_commission, costs.commission_per_share * f["nominal_qty"])) < 1e-6
                    and not f["execution_issues"],
                    f"Price or costs differ {f}",
                )
                outside += not low <= expected <= high
                delayed += deferred
                if side == 1:
                    trigger = orders[f["order_id"]]["trigger_price"]
                    below += expected <= trigger
                    high_below += high < trigger
                inventory[symbol] += f["fill_quantity"]
                cash -= f["fill_quantity"] * f["fill_price"] + f["fee"]
            invested = value()
            require(sum(q > 0 for q in inventory.values()) <= costs.max_positions, "Too many positions")
            peak = max(peak, invested / (cash + invested))
        require(abs(cash + invested - marked) <= 0.01, f"Bad closing value {day}")
        capital += invested
        close_weights.append(invested / marked)
    require(not timeline and not signals and not any(inventory.values()), "Missing bar or inventory")
    require(abs(np.mean(close_weights) - metrics["exposure"]) < 1e-6, "Exposure mismatch")
    return dict(
        outside=outside,
        deferred=delayed,
        signal_below=cheap,
        buy_below=below,
        bar_below=high_below,
        peak=peak,
        capital=capital / len(days),
        exposure=np.mean(close_weights),
    )


def portfolio(root, quarter, variant, plan, bridge, masks):
    case = load(root / f"{quarter}_{variant}.json")
    folder = root / "runs" / case["directory"]
    symbols = [s for s, v in plan["selection"][quarter].items() if v == "complete"]
    days = quarter_days(quarter)
    cfg = config_for(root, quarter, symbols, variant)
    require(audited(folder, cfg, days) == case, folder)
    evidence = case["evidence"]
    require(all(evidence[k] == v for k, v in plan["source"].items()), "Source mismatch")
    metrics = load(folder / "metrics_summary.json")
    trace = load(folder / "setup_trace.json")
    orders = {o["order_id"]: o for o in load(folder / "lean_order_intents.json")}
    fills = load(folder / "lean_fills_raw.json")
    grouped = defaultdict(list)
    for f in fills:
        grouped[f["setup_lot_id"]].append(f)
    candidates = set()
    for e in trace:
        if e["event_type"] in {"formation_evaluated", "scanner_rejected"}:
            require(
                datetime.fromisoformat(e["scan_available_utc"]) == regular_close_utc(date.fromisoformat(e["scan_day"])),
                f"Unexpected scan time {e}",
            )
        if e["event_type"] == "formation_evaluated":
            key = e["symbol"], e["trade_day"]
            require(e["evidence"]["failed_masks_from_4_days"] == masks[key], f"Different formation {key}")
        if e["event_type"] == "candidate_created":
            candidates.add((e["symbol"], e["trade_day"]))
    selected = bridge[bridge.variant == variant].set_index(["symbol", "day"])
    require(candidates == set(selected.index), f"Candidate mismatch {folder} {candidates ^ set(selected.index)}")
    detail = audit_fills(folder, days, fills, orders, metrics, cfg.execution)
    pos = []
    for lot, group in grouped.items():
        first, last = group[0], group[-1]
        key = first["symbol"], first["trade_day"]
        a = selected.loc[key]
        order = orders[first["order_id"]]
        risk = first["qty"] * (order["sizing_price"] - order["stop_price"])
        actual = first["qty"] * (first["fill_price"] - order["stop_price"])
        net = sum(-f["fill_quantity"] * f["fill_price"] - f["fee"] for f in group)
        buy, sale = local(first["fill_ts_utc"]), local(last["fill_ts_utc"])
        require(
            first["role"] == "entry"
            and all(f["role"] == "exit" for f in group[1:])
            and sum(f["fill_quantity"] for f in group) == 0
            and risk > 0,
            lot,
        )
        pos.append(
            dict(
                period=quarter,
                variant=variant,
                symbol=key[0],
                day=key[1],
                state=a.state,
                net=net,
                r=net / risk,
                fill_r=net / actual if actual > 0 else None,
                risk=risk,
                slippage=sum(f["slippage"] for f in group),
                fees=sum(f["fee"] for f in group),
                reason=last["exit_reason"],
                held=days.index(sale[0]) - days.index(buy[0]),
                same_signal=local(first["signal_ts_utc"])[1] == a.signal,
                same_buy=buy == (a.buy_day, a.buy) and abs(first["fill_price"] - a.price) < 1e-6,
                same_exit=sale == (a.exit_day, a.exit) and a.reason == last["exit_reason"],
                lot=lot,
            )
        )
    require(len(pos) == case["buys"] and len(pos) + sum(case["reasons"].values()) == len(candidates), folder)
    requests = [p for f in folder.glob("failed-data-requests*.txt") for p in f.read_text().splitlines()]
    stats = dict(
        period=quarter,
        variant=variant,
        symbols=len(symbols),
        days=len(days),
        candidates=len(candidates),
        positions=len(pos),
        fills=len(fills),
        parts=metrics["num_closed_lots"],
        net=case["net"],
        status=metrics["quality_status"],
        max_dd=metrics["max_drawdown_pct"],
        directory=folder.name,
        quotes=sum(p.endswith("_quote.zip") for p in requests),
        other=sum(not p.endswith("_quote.zip") for p in requests),
        **detail,
        **case["reasons"],
        **{k: evidence[k] for k in ("data_sha256", "image", "experiment_id", "execution_id")},
    )
    daily = pd.DataFrame(dict(period=quarter, day=days, variant=variant, equity=metrics["equity_curve"]))
    daily["return_bp"] = (daily.equity / daily.equity.shift(fill_value=cfg.execution.initial_cash) - 1) * 10000
    return stats, pos, daily


def contrast(variant):
    """Orient every estimate as the effect of adding the named requirement."""
    return ("wp9", variant) if variant.startswith("without_") else (variant, "control")


def differences(matrix):
    return pd.DataFrame({v: matrix[a] - matrix[b] for v in CONTRASTS for a, b in [contrast(v)]})


def bootstrap(matrix, weights, block=20, repetitions=10000):
    """Circular moving blocks stratified by period. Resample all symbols/variants together."""
    rng = np.random.default_rng(14)
    x = differences(matrix)
    actual = x.sum() / weights.sum()
    draws = np.zeros((repetitions, x.shape[1] + 1))
    for _, piece in x.groupby(level="period"):
        values = np.column_stack([piece.to_numpy(), weights.loc[piece.index].to_numpy()])
        n = len(piece)
        size = min(block, n)
        prefix = np.vstack([np.zeros(values.shape[1]), np.cumsum(np.vstack([values, values]), axis=0)])
        for first in range(0, n, size):
            start = rng.integers(0, n, repetitions)
            draws += prefix[start + min(size, n - first)] - prefix[start]
    draws = draws[draws[:, -1] > 0]
    deviations = draws[:, :-1] / draws[:, [-1]] - actual.to_numpy()
    radius = np.quantile(abs(deviations).max(axis=1), 0.95)
    return pd.DataFrame(dict(delta=actual, lower=actual - radius, upper=actual + radius)).rename_axis("variant")


def summarize(rows):
    returns = rows.net
    gains = returns[returns > 0]
    losses = returns[returns < 0]
    gross = gains.sum()
    winners = rows[returns > 0].groupby("symbol").net.sum()
    return dict(
        n=len(rows),
        win_rate=(returns > 0).mean(),
        avg_win=gains.mean(),
        avg_loss=losses.mean(),
        pf=gross / -losses.sum() if len(losses) else None,
        mean_usd=returns.mean(),
        net=returns.sum(),
        mean_r=rows.r.mean(),
        median_r=rows.r.median(),
        mean_fill_r=rows.fill_r.mean(),
        missing_fill_r=rows.fill_r.isna().sum(),
        held=rows.held.mean(),
        large=(rows.r >= 3).sum(),
        forced=(rows.reason == "force_flatten_end").sum(),
        forced_pct=(rows.reason == "force_flatten_end").mean(),
        top_trade=gains.max() / gross if gross else None,
        top_ticker=winners.max() / gross if gross else None,
        leader=winners.idxmax() if gross else None,
        net_ex_best=returns.sum() - gains.max() if gross else returns.sum(),
        net_double_slip=returns.sum() - rows.slippage.sum(),
        planned_risk=rows.risk.sum(),
    )


def grouped_stats(rows, periods):
    out = []
    for p in [*periods, "all"]:
        frame = rows if p == "all" else rows[rows.period == p]
        for v in VARIANTS:
            subset = frame[frame.variant == v]
            out.append(dict(period=p, variant=v, **summarize(subset)))
    return pd.DataFrame(out)


def impacts(rows):
    by_variant = {v: rows[rows.variant == v].set_index(["period", "symbol", "day"]) for v in VARIANTS}
    results = []
    for v in CONTRASTS:
        tighter, looser = (by_variant[k] for k in contrast(v))
        missed = looser[~looser.index.isin(tighter.index)]
        new = tighter[~tighter.index.isin(looser.index)]
        overlap = tighter.index.intersection(looser.index)
        results.append(
            dict(
                variant=v,
                missed=len(missed),
                losses=(missed.net < 0).sum(),
                wins=(missed.net > 0).sum(),
                large=(missed.r >= 3).sum(),
                missed_net=missed.net.sum(),
                missed_r=missed.r.sum(),
                new=len(new),
                new_net=new.net.sum(),
                common=len(overlap),
                common_delta=tighter.loc[overlap].net.sum() - looser.loc[overlap].net.sum(),
                delta=tighter.net.sum() - looser.net.sum(),
            )
        )
    return pd.DataFrame(results)


def tables(output, prefix, matrix, weights):
    output.mkdir(exist_ok=True, parents=True)
    for size in (20, 40):
        result = bootstrap(matrix, weights, size)
        for k, sub in matrix.groupby(level="period"):
            n = weights.loc[sub.index].sum()
            result[k] = differences(sub).sum() / n if n else np.nan
        result.to_csv(output / f"{prefix}-bootstrap{size}.csv")


def read_positions(directory, keys):
    coverage = pd.concat([pd.read_csv(directory / f"{k}-coverage.csv.gz") for k in keys], ignore_index=True)
    raw = pd.concat([pd.read_csv(directory / f"{k}-decisions.csv.gz") for k in keys], ignore_index=True)
    identifier = ["period", "symbol", "day"]
    eligible = coverage.loc[coverage.screening == "eligible"]
    control = raw.loc[raw["mode"] == "high_20"]
    require(
        not coverage.duplicated(identifier).any() and not raw.duplicated([*identifier, "mode"]).any(),
        "Repeated session or decision",
    )
    require(
        (eligible.previous >= HISTORY).all()
        and set(eligible.set_index(identifier).index) == set(control.set_index(identifier).index),
        "Missing control or incomplete prior history",
    )
    expanded = raw.assign(variant=raw.profiles.str.split("|", regex=False)).explode("variant", ignore_index=True)
    require(
        not expanded.duplicated([*identifier, "variant"]).any() and expanded.variant.isin(VARIANTS).all(),
        "Invalid filter membership",
    )
    return coverage, expanded


def single_report(inputs, output, labels, prefix):
    coverage, expanded = read_positions(inputs, labels)
    rows = expanded[expanded.status == "closed"].copy()
    out = grouped_stats(rows, labels)
    totals = expanded.groupby(["period", "variant", "status"]).size().unstack(fill_value=0)
    grouped = totals.groupby(level="variant").sum().reset_index().assign(period="all").set_index(["period", "variant"])
    counts = pd.concat([totals, grouped])
    counts["candidates"] = counts.sum(axis=1)
    merged = out.merge(counts.reset_index(), on=["period", "variant"], how="left")
    merged[counts.columns] = merged[counts.columns].fillna(0).astype(int)
    merged.to_csv(output / f"{prefix}-summary.csv", index=False)
    impacts(rows).to_csv(output / f"{prefix}-blocked.csv", index=False)
    tallies = []
    for p, subset in coverage.groupby("period"):
        tallies.append(
            dict(
                period=p,
                symbols=subset.symbol.nunique(),
                observed_symbols=subset[subset.observed > 0].symbol.nunique(),
                days=subset.day.nunique(),
                symbol_days=len(subset),
                complete=subset.complete.sum(),
                retro=subset.retrospective.sum(),
                missing=(subset.observed == 0).sum(),
                **{f"prior{n}": (subset.previous >= n).sum() for n in (21, 103, 123)},
                **subset.screening.value_counts().to_dict(),
            )
        )
    pd.DataFrame(tallies).to_csv(output / f"{prefix}-coverage.csv", index=False)
    index = coverage.groupby(["period", "day"]).size().index
    control = rows[rows.variant == "control"]
    weights = control.groupby(["period", "day"]).size().reindex(index, fill_value=0)
    matrix = (
        rows.pivot_table(index=["period", "day"], columns="variant", values="r", aggfunc="sum")
        .reindex(index=index, columns=VARIANTS, fill_value=0)
        .fillna(0)
    )
    tables(output, prefix, matrix, weights)
    states = []
    for state, subset in rows.groupby("state"):
        n = (subset.variant == "control").sum()
        for v in VARIANTS:
            selected = subset[subset.variant == v]
            states.append(
                dict(
                    state=state,
                    variant=v,
                    control_n=n,
                    n=len(selected),
                    net_r=selected.r.sum(),
                    per_chance=selected.r.sum() / n if n and v not in ("opening", "base") else None,
                )
            )
    pd.DataFrame(states).to_csv(output / f"{prefix}-states.csv", index=False)
    if prefix == "A":
        retained = pd.DataFrame(
            {
                v: control.profiles.str.split("|", regex=False).apply(lambda x, name=v: name in x)
                for v in VARIANTS
                if v.startswith("only_")
            }
        )
        retained.corr().to_csv(output / "A-correlations.csv")
        (retained.astype(int).T @ retained.astype(int)).to_csv(output / "A-overlap.csv")
        control.to_csv(output / "A-opportunities.csv", index=False)
        # Descriptive sensitivity checks, never used to choose new variants.
        keep = []
        for _, group in control.groupby(["period", "symbol"]):
            last_exit = ""
            for record in group.sort_values("day").itertuples():
                if record.day > last_exit:
                    keep.append((record.period, record.symbol, record.day))
                    last_exit = record.exit_day
        index = pd.MultiIndex.from_frame(rows[["period", "symbol", "day"]])
        samples = {
            "first_nonoverlapping": rows[index.isin(keep) & rows["mode"].eq("high_20")],
            "without_TSLA_NVDA": rows[~rows.symbol.isin(["TSLA", "NVDA"])],
            "retrospective": rows[
                index.isin(pd.MultiIndex.from_frame(coverage.loc[coverage.retrospective, ["period", "symbol", "day"]]))
            ],
        }
        sensitivity = pd.concat([grouped_stats(s, labels).assign(sample=k) for k, s in samples.items()])
        sensitivity.loc[
            ~((sensitivity["sample"] == "first_nonoverlapping") & sensitivity.variant.isin(["opening", "base"]))
        ].to_csv(output / "A-sensitivity.csv", index=False)
    return rows


def portfolio_report(root, inputs, output, quarters):
    plan = load(root / "plan.json")
    stats, positions, days = [], [], []
    for quarter in quarters:
        coverage, bridge = read_positions(inputs, [quarter])
        masks = {
            (e.symbol, e.day): list(map(int, e.masks.split(",")))
            for e in coverage[coverage.screening == "eligible"].itertuples()
        }
        wp9 = load(root / f"{quarter}_wp9.json")
        selected = {
            (e["symbol"], e["trade_day"]): e["evidence"]["selected"]
            for e in load(root / "runs" / wp9["directory"] / "setup_trace.json")
            if e["event_type"] == "formation_evaluated"
        }
        require(set(selected) == set(masks), "Missing WP9 screens")
        check_legacy(root / "runs" / wp9["directory"], quarter_days(quarter), selected)
        for variant in VARIANTS:
            row, pos, daily = portfolio(root, quarter, variant, plan, bridge, masks)
            stats.append(row)
            positions.extend(pos)
            days.append(daily)
        print("Checked", quarter, flush=True)
    runs = pd.DataFrame(stats)
    raw = pd.DataFrame(positions)
    daily = pd.concat(days, ignore_index=True)
    require(runs.groupby("period").data_sha256.nunique().max() == 1 and runs.image.nunique() == 1, "Unmatched sources")
    runs.to_csv(output / "B-runs.csv", index=False)
    raw.to_csv(output / "B-positions.csv", index=False)
    daily.to_csv(output / "B-equity.csv", index=False)
    impacts(raw).to_csv(output / "B-blocked.csv", index=False)
    summary = grouped_stats(raw, quarters)
    combined = []
    for v, sub in runs.groupby("variant"):
        combined.append(
            dict(
                period="all",
                variant=v,
                symbols=len(
                    set().union(
                        *[{s for s, status in plan["selection"][p].items() if status == "complete"} for p in quarters]
                    )
                ),
                days=sub.days.sum(),
                candidates=sub.candidates.sum(),
                positions=sub.positions.sum(),
                fills=sub.fills.sum(),
                capital=np.average(sub.capital, weights=sub.days),
                peak=sub.peak.max(),
                exposure=np.average(sub.exposure, weights=sub.days),
                max_dd=sub.max_dd.max(),
                **{name: sub[name].sum() for name in runs if name.startswith(("ENTRY_", "STOP_"))},
            )
        )
    cols = list(combined[0])
    extra = pd.concat([runs[cols], pd.DataFrame(combined)], ignore_index=True)
    summary.merge(extra, on=["period", "variant"]).to_csv(output / "B-summary.csv", index=False)
    matrix = daily.pivot(index=["period", "day"], columns="variant", values="return_bp")
    tables(output, "B", matrix, pd.Series(1, index=matrix.index))
    return runs


def report(inputs, root, output, quarters):
    sources = load(inputs / "sources.json")
    require(
        sources["periods"] == {k: list(v) for k, v in PERIODS.items()}
        and sources["quarters"] == {k: list(v) for k, v in QUARTERS.items()}
        and sources["tickers"] == TICKERS
        and sources["costs"] == COSTS.model_dump(),
        "Study settings changed",
    )
    split_hash = sha256_file(SPLIT_EVENTS_FILE)
    for info in sources["price_units"].values():
        require(info["archive_sha256"] == split_hash, "Split evidence changed")
    for path, digest in sources["files"].items():
        require((sha256_file(Path(path)) if Path(path).exists() else None) == digest, f"Changed input {path}")
    for q in quarters:
        control = load(root / f"{q}_control.json")
        for path, digest in control["sources"].items():
            require(sources["files"][path] == digest, f"Different input in LEAN {path}")
    output.mkdir(parents=True, exist_ok=False)
    single_report(inputs, output, PERIODS, "A")
    single_report(inputs, output, quarters, "bridge")
    portfolio_report(root, inputs, output, quarters)
    files = [
        ROOT / "Docs/WP14-Versuchsplan.md",
        *[
            ROOT / "scripts" / f"{name}.py"
            for name in ("run_filter_study", "study_filter_positions", "report_filter_study")
        ],
        root / "plan.json",
        *inputs.glob("*.*"),
    ]
    (output / "verification.json").write_text(json.dumps({str(p): sha256_file(p) for p in files}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--quarters", nargs="+", choices=QUARTERS, default=list(QUARTERS))
    args = parser.parse_args()
    report(args.inputs, args.root, args.output, args.quarters)
