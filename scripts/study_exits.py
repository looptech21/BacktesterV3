"""Audit completed single-symbol one-minute pilots. All forward labels are retrospective."""

import argparse
import hashlib
import io
import json
import math
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd

from backtester.analysis.minute_audit import NY, indexed_bars, regular_minutes
from backtester.analysis.sessions import us_equity_sessions
from backtester.config import RunConfig
from backtester.engine.algorithm.exit_engine import reached_two_r
from backtester.experiment import canonical_json, experiment_id
from backtester.paths import host_path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close_enough(a, b, tolerance=1e-6):
    return math.isclose(a, b, abs_tol=tolerance, rel_tol=0)


def read(directory, name):
    return json.loads((directory / f"{name}.json").read_bytes())


def source_evidence(quality, symbol, end):
    """Keep separate reference files identifiable, even for the same symbol and dates."""
    mode = quality["preflight"]["mode"]
    if "selected_minutes" in quality:
        selected = quality["selected_minutes"]
        require(
            mode == "acceptance"
            and selected["source"] == "selected_raw_minutes"
            and selected["end_date"] >= end.isoformat(),
            "Invalid primary extract",
        )
        return {"source": "primary", "horizon": selected["end_date"]}
    require(mode == "diagnostic", "Unrecognised minute source")
    root = host_path(quality["inputs"][0]["path"]).parents[3]
    reference = read(root, "reference")
    outputs = {Path(path.replace("\\", "/")): digest for path, digest in reference["outputs"].items()}
    require(
        reference["scope"] == "diagnostic_only"
        and reference["symbol"] == symbol
        and reference["end"] >= end.isoformat()
        and all(outputs[host_path(i["path"]).relative_to(root)] == i["sha256"] for i in quality["inputs"])
        and hashlib.sha256(host_path(reference["source"]).read_bytes()).hexdigest() == reference["sha256"],
        "Unverified reference extract",
    )
    return {"source": "reference_only", "horizon": reference["end"], "file_sha256": reference["sha256"]}


def load_minutes(quality, symbol, start, end):
    """Match the exact LEAN inputs. Never choose between duplicates or bridge a missing minute."""
    check = quality["preflight"]
    info = check["symbols"][symbol]
    require(
        quality["source_minutes"] == 1
        and quality["lean_feed_scope"] == "rth"
        and quality["split_adjustment_mode"] == "none"
        and not (quality["errors"] or check["errors"] or info["unreadable_years"] or info["splits"])
        and not (info["affected_days"] or info["missing_sessions"] or info["adjusted_units"]),
        "Requires a verified split-free regular minute extract",
    )
    frames = []
    for item in quality["inputs"]:
        payload = host_path(item["path"]).read_bytes()
        require(item["symbol"] == symbol and hashlib.sha256(payload).hexdigest() == item["sha256"], "Input changed")
        frames.append(indexed_bars(pd.read_parquet(io.BytesIO(payload)), symbol))
    grid = regular_minutes(start, end)
    frame = pd.concat(frames).sort_index()
    frame = frame.loc[grid[0] : grid[-1]]
    require(frame.index.equals(grid), "Incomplete or ambiguous minute grid")
    # Parquet labels starts. LEAN makes the bar available at its end, in 1/10000 USD.
    frame.index = (frame.index + pd.Timedelta(minutes=1)).tz_convert(NY)
    require(frame.index[-1] == pd.Timestamp(info["last_bar_utc"]), "Last bar differs from preflight")
    return frame[["open", "high", "low", "close"]].round(4)


def stamp(row, key="fill_ts_utc"):
    return pd.Timestamp(row[key]).tz_convert(NY)


def verify_orders(directory, fills, bars, config):
    """One completed fill per order. Reject partial executions, not multiple separate sales."""
    orders = read(directory, "lean_order_intents")
    events = read(directory, "lean_order_events_raw")
    intents = {order["order_id"]: order for order in orders}
    executions = {(e["order_id"], e["order_event_id"]): e for e in events if e["fill_quantity"]}
    require(
        len(fills) == len({x["order_id"] for x in fills}) == len(orders) == len(executions)
        and len(executions) == sum(bool(e["fill_quantity"]) for e in events),
        "Incomplete order journal or partial executions",
    )
    for row in fills:
        intent = intents[row["order_id"]]
        event = executions[row["order_id"], row["order_event_id"]]
        signal, submit, fill = stamp(row, "signal_ts_utc"), stamp(row, "submit_ts_utc"), stamp(row)
        require(
            signal in bars.index
            and fill in bars.index
            and signal < submit <= fill
            and bars.index.get_loc(fill) == bars.index.get_loc(signal) + 1
            and signal == stamp(intent, "signal_ts_utc")
            and submit == stamp(intent, "submit_ts_utc")
            and fill == stamp(event, "event_ts_utc")
            and intent["terminal_status"] == "filled"
            and not row["execution_issues"]
            and intent["qty"] == row["qty"]
            and intent["side"] == row["side"]
            and intent["role"] == row["role"]
            and intent["stop_price"] == row["stop_price"]
            and intent["setup_lot_id"] == row["setup_lot_id"]
            and all(event[k] == row[k] for k in ("symbol", "fee", "fill_price", "fill_quantity"))
            and row["symbol"] == config.resolved_tickers()[0]
            and row["experiment_id"] == experiment_id(config),
            "Fill, order or bar timing mismatch",
        )
        sign = 1 if row["role"] == "entry" else -1
        costs = config.execution
        expected = bars.at[fill, "close"] * (1 + sign * costs.slippage_bps / 10_000)
        require(
            row["fill_quantity"] == sign * row["qty"]
            and row["qty"] > 0
            and close_enough(expected, row["fill_price"])
            and close_enough(row["fee"], max(costs.min_commission, costs.commission_per_share * row["qty"])),
            "Unsupported fill model or fee mismatch",
        )
    return intents


def next_close_labels(daily, day, price):
    """Missing follow-up stays missing, including a forced sale on the last day."""
    offset = daily.index.get_loc(day)
    return {
        f"d{n}_pct": 100 * (float(daily.iloc[offset + n]) / price - 1) if offset + n < len(daily) else None
        for n in (0, 1, 3, 5)
    }


def missed_moves(bars, positions, decisions, rejections):
    """Classify every day, with one label per day irrespective of the number of entry windows."""
    daily = bars.close.groupby(bars.index.date).last()
    reasons = defaultdict(Counter)
    for row in decisions:
        reasons[row["trade_day"]][row["final_reason_code"] or row["status"]] += 1
    for row in rejections:
        reasons[row["trade_day"]][row["reason_code"]] += 1
    days = []
    for day, frame in bars.groupby(bars.index.date):
        mark = float(frame.close.iloc[4])
        change = next_close_labels(daily, day, mark)["d3_pct"]
        bought = any(pd.Timestamp(p["entry"]).date() == day for p in positions)
        held = any(pd.Timestamp(p["entry"]).date() < day <= pd.Timestamp(p["exit"]).date() for p in positions)
        label = "bought" if bought else "carried" if held else "no_entry"
        days.append(
            {
                "day": str(day),
                "status": label,
                "reasons": dict(reasons[str(day)]),
                "close_0935": mark,
                "d3_pct": change,
                "missed": None if change is None else label == "no_entry" and change >= 10,
            }
        )
    return days


def cash_flow(row):
    return -row["fill_quantity"] * row["fill_price"] - row["fee"]


def protect_after_close(bars, fills, costs):
    """One diagnostic overlay on a fixed trade, never a new portfolio or a fill at the stop."""
    entry, last = fills[0], fills[-1]
    price = entry["fill_price"]
    target = price + 2 * (price - entry["stop_price"])
    # Only a completed session can arm the rule. An earlier original exit always takes priority.
    window = bars.loc[stamp(entry) : stamp(last, "signal_ts_utc")]
    completed = window[window.index.date < window.index[-1].date()]
    closes = completed.groupby(completed.index.date).tail(1)
    armed = closes[closes.close >= target]
    if armed.empty:
        return {"status": "not_active"}
    day = armed.index[0].date()
    live = window[window.index.date > day]
    hits = live[live.low <= price]
    result = {"status": "unchanged", "armed_after": str(day)}
    if hits.empty:
        return result
    signal = hits.index[0]
    if any(stamp(f, "signal_ts_utc") <= signal <= stamp(f) for f in fills[1:]):
        return {**result, "status": "original_order_priority", "signal": str(signal)}
    prior = [row for row in fills if stamp(row) < signal]
    qty = sum(row["fill_quantity"] for row in prior)
    fill = bars.index[bars.index.get_loc(signal) + 1]
    sale = float(bars.at[fill, "close"]) * (1 - costs.slippage_bps / 10_000)
    fee = max(costs.min_commission, qty * costs.commission_per_share)
    return {
        **result,
        "status": "earlier",
        "signal": str(signal),
        "exit": str(fill),
        "price": sale,
        "qty": qty,
        "net": sum(map(cash_flow, prior)) + sale * qty - fee,
    }


def verify_daily_exit(bars, fills, history, period):
    """Recompute the first eligible MA signal using only prior closes and completed sessions."""
    entry, final = fills[0], fills[-1]
    start, end = stamp(entry), stamp(final)
    closes = []
    for row in history:
        require(date.fromisoformat(row["trading_day"]) < bars.index[0].date(), "Future warm-up row")
        closes.append(Decimal(str(row["close"])))
    first = None
    for ts, value in bars.close.groupby(bars.index.date).tail(1).items():
        if ts >= end:
            break
        closes.append(Decimal(str(value)))
        if ts < start or len(closes) < period:
            continue
        total = sum(closes[-period:])
        if entry["setup_type"] == "episodic_pivot" and total <= Decimal(str(entry["stop_price"])) * period:
            continue
        if closes[-1] * period < total:
            first = ts
            break
    if final["exit_reason"] == "daily_ma_exit":
        require(first == stamp(final, "signal_ts_utc"), "Unexpected daily MA exit")
    else:
        require(first is None or first >= stamp(final, "signal_ts_utc"), "An earlier daily MA exit was ignored")


def position_diagnostics(bars, fills, order, config):
    """Measure from just after the entry fill until the final sale, including all reductions."""
    entry, final = fills[0], fills[-1]
    require(
        entry["role"] == "entry"
        and all(f["role"] == "exit" for f in fills[1:])
        and sum(f["fill_quantity"] for f in fills) == 0
        and all(stamp(a) < stamp(b) for a, b in zip(fills[:-1], fills[1:], strict=True)),
        "Expected one complete chronological long position",
    )
    start, end = stamp(entry), stamp(final)
    price, stop, qty = entry["fill_price"], entry["stop_price"], entry["qty"]
    risk = price - stop
    if risk <= 0:
        require(
            len(fills) == 2 and final["exit_reason"] == "entry_at_or_below_stop"
            and stamp(final, "signal_ts_utc") == start,
            "Entry through stop requires immediate liquidation",
        )
    path = bars[(bars.index > start) & (bars.index <= end)]
    peak = float(path.high.max())
    trough = float(path.low.min())
    net = sum(map(cash_flow, fills))
    signal = stamp(final, "signal_ts_utc")
    active = stop
    cursor = start
    settings = getattr(config.setups, entry["setup_type"])
    daily = bars.close.groupby(bars.index.date).last()
    raised_after = None
    if settings.breakeven_after_2r:
        raised_after = next(
            (d for d, c in daily.items() if start.date() <= d < end.date() and reached_two_r(price, stop, c)),
            None,
        )
    for f in fills[1:]:
        pending = stamp(f, "signal_ts_utc")
        observed = bars[(bars.index > cursor) & (bars.index <= pending)]
        thresholds = pd.Series(active, index=observed.index)
        if raised_after:
            thresholds.loc[thresholds.index.date > raised_after] = price
            if pending.date() > raised_after:
                active = price
        hits = observed[observed.low <= thresholds]
        if f["exit_reason"] == "intraday_stop":
            require(not hits.empty and hits.index[0] == pending, "Not the first stop touch")
        else:
            require(hits.empty, "An earlier stop was ignored")
        cursor = stamp(f)
        if (
            f["exit_reason"].startswith("partial_exit_day")
            and config.setups.common_breakout.move_stop_to_be_after_partial
        ):
            active = max(active, price)
    result = {
        "lot": entry["setup_lot_id"],
        "entry": str(start),
        "exit": str(end),
        "price": price,
        "qty": qty,
        "initial_stop": stop,
        "active_stop": active,
        "trigger": order["trigger_price"],
        "below_trigger": price < order["trigger_price"],
        "signal_close": float(bars.at[stamp(entry, "signal_ts_utc"), "close"]),
        "planned_risk": qty * (order["sizing_price"] - stop),
        "initial_risk": qty * risk if risk > 0 else None,
        "mfe_r": max(0, (peak - price) / risk) if risk > 0 else None,
        "mae_r": max(0, (price - trough) / risk) if risk > 0 else None,
        "peak": peak,
        "peak_time": str(path.high.idxmax()),
        "trough": trough,
        "net": net,
        "net_r": net / (qty * risk) if risk > 0 else None,
        "exit_signal": str(signal),
        "reason": final["exit_reason"],
        "exit_price": final["fill_price"],
        "exit_qty": final["qty"],
        "sales": len(fills) - 1,
        "forced": final["exit_reason"] == "force_flatten_end",
        "after_exit": next_close_labels(daily, end.date(), final["fill_price"]),
        "protection": (
            {"status": "configured", "armed_after": str(raised_after) if raised_after else None}
            if settings.breakeven_after_2r
            else protect_after_close(bars, fills, config.execution)
        ),
    }
    if risk <= 0:
        result["protection"] = {"status": "entry_at_or_below_stop"}
    if final["exit_reason"] == "intraday_stop":
        result["touch"] = {
            "low": float(bars.at[signal, "low"]),
            "close": float(bars.at[signal, "close"]),
            "close_confirms": bool(bars.at[signal, "close"] <= active),
            "fill_minus_stop_usd": (final["fill_price"] - active) * final["qty"],
        }
    return result


def verify_reentries(bars, lots, trace, orders, config):
    """Require a dated parent stop and recompute the new breakout independently."""
    links = {}
    for event in trace:
        if event["event_type"] != "candidate_created" or not event.get("reentry_of"):
            continue
        parent, lot = event["reentry_of"], event["setup_lot_id"]
        rows = lots.get(parent, [])
        require(
            rows and not parent.endswith("|retry") and lot.endswith("|retry")
            and lot not in links and parent not in links.values()
            and rows[-1]["exit_reason"] == "intraday_stop"
            and stamp(rows[0]).date() == stamp(rows[-1]).date()
            and rows[0]["setup_type"] == event["setup_type"]
            and getattr(config.setups, event["setup_type"]).reentry_after_stop,
            "Invalid parent for re-entry",
        )
        prior = stamp(rows[-1]).date()
        day = date.fromisoformat(event["trade_day"])
        require(
            us_equity_sessions(prior, day) == (prior, day) and event["scan_day"] == str(prior)
            and event["entry_stage"] == 5,
            "Re-entry outside next regular session",
        )
        links[lot] = parent
        if lot in lots:
            entry = lots[lot][0]
            signal = stamp(entry, "signal_ts_utc")
            today = bars[bars.index.date == day]
            trigger = max(bars.loc[bars.index.date == prior, "high"].max(), today.high.iloc[:5].max())
            require(
                signal.date() == day and signal > today.index[4] and bars.at[signal, "close"] > trigger
                and close_enough(orders[entry["order_id"]]["trigger_price"], trigger)
                and close_enough(entry["stop_price"], today.loc[:signal, "low"].min()),
                "Unconfirmed re-entry",
            )
    require(all(lot in links for lot in lots if lot.endswith("|retry")), "Unlinked re-entry")
    return links


def verify_account(bars, fills, metrics, config):
    """Replay daily cash plus inventory from raw orders, independent of the closed-lot file."""
    cash, held = config.execution.initial_cash, 0
    by_day = defaultdict(list)
    for row in fills:
        by_day[stamp(row).date()].append(row)
    marks = []
    for day, close in bars.close.groupby(bars.index.date).last().items():
        for row in by_day[day]:
            cash += cash_flow(row)
            held += row["fill_quantity"]
            require(held >= 0, "Negative position")
        marks.append(cash + held * close)
    require(
        held == 0
        and metrics["portfolio_status"] == "complete"
        and len(marks) == len(metrics["equity_curve"])
        and all(close_enough(a, b, 0.01) for a, b in zip(marks, metrics["equity_curve"], strict=True))
        and close_enough(cash - config.execution.initial_cash, metrics["net_pnl"])
        and close_enough(metrics["portfolio_net_pnl"], metrics["net_pnl"], 0.01),
        "Portfolio or PnL mismatch",
    )


def study(directory):
    manifest = read(directory, "run_manifest")
    config = RunConfig.model_validate(read(directory, "run_config"))
    quality = read(directory, "data_quality")
    evidence = manifest["execution_evidence"]
    metrics = read(directory, "metrics_summary")
    (symbol,) = config.resolved_tickers()
    start, end = config.period.start_date, config.period.end_date
    dates = [str(d) for d in us_equity_sessions(start, end)]
    debug = read(directory, "lean_runtime_debug")
    require(
        manifest["status"] == "ok"
        and manifest["parameters"] == read(directory, "run_config")
        and manifest["experiment_id"] == evidence["experiment_id"] == experiment_id(config)
        and evidence["data_sha256"] == hashlib.sha256(canonical_json(quality).encode()).hexdigest()
        and evidence["image"]
        and evidence["source_sha256"]
        and [s["stage"] for s in manifest["stages"]] == ["convert", "lean", "parse", "match", "metrics"]
        and all(s["status"] == "ok" for s in manifest["stages"])
        and not (debug["precomputed_indicator_hits"] or debug["precomputed_indicator_load_errors"])
        and debug["daily_bars"] == len(dates)
        and metrics["equity_dates"] == dates
        and quality["start_date"] == str(start)
        and quality["end_date"] == str(end)
        and not read(directory, "open_lots"),
        "Incomplete or inconsistent execution evidence",
    )
    source = source_evidence(quality, symbol, end)
    bars = load_minutes(quality, symbol, start, end)
    fills = read(directory, "lean_fills_raw")
    trades = read(directory, "trades")
    orders = verify_orders(directory, fills, bars, config)
    verify_account(bars, fills, metrics, config)
    lots = defaultdict(list)
    for row in fills:
        lots[row["setup_lot_id"]].append(row)
    links = verify_reentries(bars, lots, read(directory, "setup_trace"), orders, config)
    positions = []
    for lot, rows in lots.items():
        period = getattr(config.setups, rows[0]["setup_type"]).trailing_ma_days
        verify_daily_exit(bars, rows, quality["preflight"]["history"][symbol], period)
        position = position_diagnostics(bars, rows, orders[rows[0]["order_id"]], config)
        position["reentry_of"] = links.get(lot)
        matched = [t for t in trades if t["setup_lot_id"] == lot]
        require(
            sum(t["qty"] for t in matched) == position["qty"]
            and close_enough(sum(t["pnl_net"] for t in matched), position["net"]),
            "Closed lot mismatch",
        )
        positions.append(position)
    require(
        len(fills) == metrics["num_fills"]
        and len(trades) == metrics["num_trades"]
        and {t["setup_lot_id"] for t in trades} == set(lots),
        "Missing or unexpected trades",
    )
    decisions = read(directory, "setup_decisions")
    require(
        {d["setup_lot_id"] for d in decisions if d["status"] == "taken"} == set(lots),
        "Decision and entry records differ",
    )
    days = missed_moves(bars, positions, decisions, read(directory, "scanner_rejections"))
    return {
        "run": directory.name,
        "symbol": symbol,
        "period": config.period.model_dump(mode="json"),
        "evidence": evidence,
        "data": source,
        "sources": [i["sha256"] for i in quality["inputs"]],
        "fills": len(fills),
        "closed_lots": len(trades),
        "net": metrics["net_pnl"],
        "setups": config.setups.model_dump(mode="json"),
        "execution": config.execution.model_dump(mode="json"),
        "reasons": dict(Counter(d["final_reason_code"] for d in decisions if d["final_reason_code"])),
        "positions": positions,
        "reentry_candidates": links,
        "days": days,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", type=Path, nargs="+")
    parser.add_argument("--output", type=Path, help="New JSON file. By default write to stdout.")
    args = parser.parse_args()
    reports = []
    for directory in args.directories:
        try:
            reports.append(study(directory))
        except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
            parser.error(f"{directory}: {exc}")
    text = json.dumps(reports, indent=2, allow_nan=False)
    if args.output:
        with args.output.open("x", encoding="utf-8") as out:
            out.write(text + "\n")
    else:
        print(text)


if __name__ == "__main__":
    main()
