"""Position-level WP14 study. One unencumbered account per possible symbol and session."""

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from backtester.analysis.market_data import history_dates, session_row
from backtester.analysis.sessions import regular_close_minute, us_equity_sessions
from backtester.config import ExecutionConfig
from backtester.engine.algorithm.policies import limit_entry
from backtester.engine.data_converter import ConversionConfig, _prepare_frame, _symbol_stats
from backtester.engine.historical import frozen_units, nominal_closes, restore_units
from backtester.engine.selected_minutes import sha256_file
from backtester.engine.split_adjustments import load_split_events
from backtester.engine.strategies.formation import HISTORY, measure
from backtester.paths import SPLIT_EVENTS_FILE

if __package__:
    from .run_filter_study import FEED, QUARTERS, TICKERS, VARIANTS
else:
    from run_filter_study import FEED, QUARTERS, TICKERS, VARIANTS

PERIODS = {
    "D": ("2018-07-02", "2020-12-31"),
    "V": ("2021-01-04", "2022-06-30"),
    "T1": ("2023-01-03", "2023-09-29"),
    "T2": ("2024-01-02", "2024-03-28"),
}
COSTS = ExecutionConfig(max_position_fraction=0.1, reserve_trading_costs=True)
SLIP = COSTS.slippage_bps / 10_000


@dataclass
class Session:
    day: date
    units: float
    # New York minute of availability, OHLCV in fixed end-of-period units
    bars: dict
    complete: bool
    summary: tuple | None
    nominal_close: float | None = None

    @property
    def end(self):
        return regular_close_minute(self.day)


def read_sessions(symbol, days, scale, events, sources):
    """Reuse the converter validation and precision, with explicit missing slots."""
    cfg = ConversionConfig(
        FEED, Path(), Path(), [symbol], days[0], days[-1], "America/New_York", "09:30", "16:00", lean_feed_scope="rth"
    )
    groups = {}
    nominal = {}
    for year in range(days[0].year, days[-1].year + 1):
        path = FEED / f"symbol={symbol}/year={year}.parquet"
        if not path.is_file():
            sources[str(path)] = None
            continue
        digest = sha256_file(path)
        if sources.setdefault(str(path), digest) != digest:
            raise ValueError(f"Source changed {path}")
        df = _prepare_frame(pd.read_parquet(path), cfg, symbol, year, 5, _symbol_stats())
        if df.empty:
            continue
        nominal.update(nominal_closes(df, tuple(events)))
        restore_units(df, scale)
        df["end"] = df.available.dt.hour * 60 + df.available.dt.minute
        if (df.end % 5).any():
            raise ValueError(f"Off-grid bars {path}")
        values = ["open", "high", "low", "close"]
        df[values] = (df[values] * 10000).round() / 10000
        df["volume"] = df.volume.round()
        for day, frame in df.groupby("trading_day"):
            bars = frame[["end", *values, "volume"]].itertuples(index=False, name=None)
            groups[day] = {end: row for end, *row in bars}
    if set(groups).difference(days):
        raise ValueError(f"Unexpected trading session {symbol}")
    sessions = []
    for day in days:
        bars = groups.get(day, {})
        info = session_row(day, {end - 5 for end in bars}, 5, [])
        complete = bool(bars and not info["unresolved_minutes"] and not info["halt_conflicts"])
        summary = None
        if complete:
            _, h, low, c, vol = zip(*bars.values(), strict=True)
            summary = max(h), min(low), c[-1], sum(vol)
        units = float(np.prod([e.ratio_new_over_old for e in events if day < e.ex_date <= days[-1]]))
        sessions.append(Session(day, units, bars, complete, summary, nominal.get(day)))
    return sessions


def universe(high, low, close, volume, nominal_close):
    if nominal_close is None:
        return "missing_nominal_close"
    if nominal_close < 5:
        return "price"
    if sum(c * v for c, v in zip(close[-20:], volume[-20:], strict=True)) / 20 < 1_000_000:
        return "adv"
    if sum((h - lo) / c for h, lo, c in zip(high[-21:], low[-21:], close[-21:], strict=True)) * 100 / 21 < 3:
        return "adr"
    return "eligible"


def cap(high, low, close):
    widths = [h - lo for h, lo in zip(high[-21:], low[-21:], strict=True)]
    tr = [max(h, c) - min(lo, c) for h, lo, c in zip(high[-14:], low[-14:], close[-15:-1], strict=True)]
    return min(sum(widths) / 21, sum(tr) / 14)


def entry(session, level, limit, last):
    """Look at successive closes. A later data gap cannot undo a prior signal."""
    if 575 not in session.bars:
        return {"status": "missing_open"}
    trigger = max(session.bars[575][1], level)
    stop = session.bars[575][2]
    for end in range(580, session.end - (15 if last else 0), 5):
        bar = session.bars.get(end)
        if bar is None:
            return {"status": "gap_before_signal"}
        _, h, low, close, _ = bar
        stop = min(stop, low)
        if h <= trigger:
            continue
        sizing = max(trigger, close)
        if sizing <= stop or sizing - stop > limit + 1e-10:
            return {"status": "stop_cap"}
        units = session.units
        shares = limit_entry(10**9, 1, sizing * units, stop * units, COSTS.initial_cash, 0, COSTS)
        if shares < 1:
            return {"status": "qty_zero"}
        return dict(
            status="signal",
            signal=end,
            trigger=trigger,
            sizing=sizing,
            stop=stop,
            signal_below=close <= trigger,
            shares=shares,
        )
    return {"status": "no_break"}


def execution(sessions, idx, end, side, *, legacy_open_slippage=False):
    """A market order submitted at the exchange close becomes a next-open fill."""
    i, minute = idx, end + 5
    session = sessions[i]
    if minute <= session.end and minute not in session.bars:
        return None
    deferred = minute == session.end
    if minute >= session.end:
        i, minute = i + 1, 575
    if i >= len(sessions) or minute not in sessions[i].bars:
        return None
    opening, high, _, close, _ = sessions[i].bars[minute]
    reference = opening if deferred else close
    slip = SLIP * (close if legacy_open_slippage else reference)
    return i, minute, reference + side * slip, high, slip


def fee(shares):
    return max(COSTS.min_commission, shares * COSTS.commission_per_share)


def position(sessions, idx, order, *, legacy_open_slippage=False):
    """Replay the first eligible standalone opportunity. Never fabricate a missing mark."""
    first = execution(sessions, idx, order["signal"], 1, legacy_open_slippage=legacy_open_slippage)
    if first is None:
        return dict(status="gap_at_buy")
    start, buy, price, high, slip = first
    shares = order["shares"]
    qty = shares * sessions[idx].units
    risk = qty * (order["sizing"] - order["stop"])
    if sessions[idx].units != sessions[start].units:
        return dict(status="capital_action")
    result = dict(
        buy_day=sessions[start].day,
        buy=buy,
        price=price,
        buy_below=price <= order["trigger"],
        bar_below=high < order["trigger"],
        risk=risk,
        nominal_shares=shares,
    )
    net = -price * qty - fee(shares)
    slippage = qty * slip
    stop = order["stop"]
    remaining = qty
    partial = False
    active_from = buy
    pending = None
    for i in range(start, len(sessions)):
        session = sessions[i]
        nominal = remaining / session.units
        if abs(nominal - round(nominal)) > 1e-6 or (
            i > start
            and not np.isclose(sessions[i - 1].units / session.units, round(sessions[i - 1].units / session.units))
        ):
            return dict(**result, status="capital_action")
        for minute in range(active_from, session.end + 1, 5):
            bar = session.bars.get(minute)
            if bar is None:
                return dict(**result, status="gap_held")
            reason = None
            sale = remaining
            # The stop is tested before a pending reduction fills. A raised
            # stop is only effective from the following candle.
            buying = i == start and minute == buy
            if buying and price <= stop:
                reason = "entry_at_or_below_stop"
            elif buying and start == idx:
                # The normal buy fills at the close. Its preceding low is unavailable for a stop.
                continue
            elif bar[2] <= stop:
                reason = "intraday_stop"
            elif i == len(sessions) - 1 and minute == session.end - 10:
                reason = "force_flatten_end"
            elif not partial and pending is None and i - start >= 3 and nominal > 1:
                reason = "partial_exit_day_3"
                sale = min(round(nominal) - 1, max(1, round(nominal * 0.3333))) * session.units
            if pending is not None:
                if pending[:2] != (i, minute):
                    raise ValueError("Missing partial execution")
                remaining -= pending[2]
                net += pending[2] * pending[3] - fee(pending[2] / session.units)
                slippage += pending[2] * pending[4]
                stop = max(stop, price)
                partial = True
                pending = None
                sale = remaining
            if minute == session.end and reason is None:
                window = sessions[i - 9 : i + 1]
                if not all(s.complete for s in window):
                    return dict(**result, status="gap_held")
                if 10 * round(bar[3] * 10000) < sum(round(s.summary[2] * 10000) for s in window):
                    reason = "daily_ma_exit"
            if reason is None:
                continue
            fill = execution(sessions, i, minute, -1, legacy_open_slippage=legacy_open_slippage)
            if fill is None:
                return dict(**result, status="gap_at_sell")
            j, end, sell, _, slip = fill
            if reason == "partial_exit_day_3":
                pending = j, end, sale, sell, slip
                continue
            if not np.isclose(sale / sessions[j].units, round(sale / sessions[j].units)):
                return dict(**result, status="capital_action")
            net += sale * sell - fee(sale / sessions[j].units)
            slippage += sale * slip
            realized = qty * (price - order["stop"])
            return dict(
                **result,
                status="closed",
                exit_day=sessions[j].day,
                exit=end,
                reason=reason,
                partial=partial,
                held=j - start,
                net=net,
                r=net / risk,
                slippage=slippage,
                fill_r=net / realized if realized > 0 else None,
            )
        active_from = 575
    return dict(**result, status="unresolved_end")


def market_state(days, sources):
    spy = read_sessions("SPY", days, 1, [], sources)
    state = {}
    for i in range(HISTORY, len(days)):
        # Only the two relevant regular closes are needed for this label.
        ends = [s.bars.get(s.end) for s in (spy[i - 63], spy[i - 1])]
        if None in ends:
            state[days[i]] = "unknown"
        else:
            change = ends[1][3] / ends[0][3] - 1
            state[days[i]] = "up" if change > 0.05 else "down" if change < -0.05 else "flat"
    return state


def evaluate(symbol, period, sessions, states, coverage, decisions):
    available = 0
    retrospective = all(s.complete for s in sessions)
    for i, current in enumerate(sessions):
        if i >= HISTORY:
            row = dict(
                period=period,
                symbol=symbol,
                day=current.day,
                state=states[current.day],
                previous=available,
                complete=current.complete,
                observed=len(current.bars),
                retrospective=retrospective,
                screening="history",
            )
            coverage.append(row)
            if available >= HISTORY:
                high, low, close, volume = map(list, zip(*(s.summary for s in sessions[i - HISTORY : i]), strict=True))
                row["nominal_close"] = sessions[i - 1].nominal_close
                row["screening"] = universe(high, low, close, volume, row["nominal_close"])
                if row["screening"] == "eligible":
                    formation = measure(high, low, close, volume)
                    row["masks"] = ",".join(map(str, formation.failures))
                    row["anchor"] = formation.anchor
                    selected = [k for k in VARIANTS[:-2] if formation.select(k) is not None]
                    levels = {"high_20": (max(high[-20:]), selected)}
                    length = formation.select("wp9")
                    if length is not None:
                        levels.update(opening=(0, ["opening"]), base=(max(high[-length:]), ["base"]))
                    limit = cap(high, low, close)
                    for mode, (level, profiles) in levels.items():
                        order = entry(current, level, limit, i == len(sessions) - 1)
                        if order["status"] == "signal":
                            order.update(position(sessions, i, order))
                        decisions.append(
                            dict(
                                period=period,
                                symbol=symbol,
                                day=current.day,
                                state=states[current.day],
                                mode=mode,
                                profiles="|".join(profiles),
                                level=level,
                                cap=limit,
                                **order,
                            )
                        )
        available = available + 1 if current.complete else 0


def study(output, lean_root):
    output.mkdir(parents=True, exist_ok=False)
    selection = json.loads((lean_root / "plan.json").read_bytes())["selection"]
    sources = {}
    cohorts = {}
    for label, (a, b) in {**PERIODS, **QUARTERS}.items():
        start, end = date.fromisoformat(a), date.fromisoformat(b)
        days = history_dates(start, HISTORY) + us_equity_sessions(start, end)
        symbols = TICKERS if label in PERIODS else [k for k, v in selection[label].items() if v == "complete"]
        units = frozen_units(FEED, SPLIT_EVENTS_FILE, set(symbols), end)
        cohorts[label] = units
        events = load_split_events(
            SPLIT_EVENTS_FILE, tickers=set(symbols), end_date=date.fromisoformat(units["horizon"])
        )
        states = market_state(days, sources)
        coverage, decisions = [], []
        for symbol in symbols:
            sessions = read_sessions(symbol, days, units["price_scale"][symbol], events.get(symbol, []), sources)
            evaluate(symbol, label, sessions, states, coverage, decisions)
        print(label, len(coverage), Counter(row["screening"] for row in coverage), flush=True)
        pd.DataFrame(coverage).to_csv(output / f"{label}-coverage.csv.gz", index=False)
        pd.DataFrame(decisions).to_csv(output / f"{label}-decisions.csv.gz", index=False)
    for path, digest in sources.items():
        if (sha256_file(Path(path)) if Path(path).exists() else None) != digest:
            raise ValueError(f"Data changed during study {path}")
    metadata = dict(
        files=sources,
        price_units=cohorts,
        periods=PERIODS,
        quarters=QUARTERS,
        costs=COSTS.model_dump(),
        deferred_slippage_basis="open",
        tickers=TICKERS,
    )
    (output / "sources.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("lean_root", type=Path)
    args = parser.parse_args()
    study(args.output, args.lean_root)
