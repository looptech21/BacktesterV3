"""Find fixed-list examples for manual verification, without simulating orders or returns."""

from __future__ import annotations

import pandas as pd

from backtester.analysis.market_data import setup_history_sessions
from backtester.analysis.minute_audit import NY
from backtester.analysis.sessions import us_equity_sessions
from backtester.config import SetupsConfig
from backtester.engine.algorithm.exit_engine import regular_close_utc
from backtester.engine.strategies.common_breakout import CommonBreakoutAdapter, CommonBreakoutParams
from backtester.engine.strategies.episodic_pivot import EpisodicPivotAdapter, EpisodicPivotParams, opening_gap_pct
from backtester.models import DailyScanContext


def reference_settings(setup: str, variant: str = "reference") -> SetupsConfig:
    if setup not in {"breakout", "pivot", "both"}:
        raise ValueError(f"Unknown strategy {setup}")
    if variant not in {"reference", "wp9"}:
        raise ValueError(f"Unknown variant {variant}")
    breakout = {"enabled": setup != "pivot"}
    pivot = {"enabled": setup != "breakout"}
    if variant == "wp9":
        if breakout["enabled"]:
            breakout.update(ma_alignment_mode="rising_contact", ma_alignment_periods=[10, 20])
        if pivot["enabled"]:
            pivot.update(
                opening_volume_mode="by_deadline", min_opening_volume_ratio=1.0, opening_volume_window_minutes=20
            )
    return SetupsConfig.model_validate(
        {
            "common_breakout": breakout,
            "episodic_pivot": pivot,
        }
    )


def excluded_dates(info: dict) -> set[str]:
    """A trusted halt can account for a gap, never for a traded bar during the halt."""
    excluded = {e["date"] for e in info["split_events"]}
    excluded.update(c["start_ny"][:10] for c in info["conflicts"] if c["regular"])
    excluded.update(r["start_ny"][:10] for r in info.get("intervals", []) if r["reason"] == "contradiction")
    for day in info["days"]:
        if day["unresolved_minutes"] or day["halt_conflicts"] or day.get("regular_bars") == 0:
            excluded.add(day["date"])
    return excluded


def reference_windows(
    symbol: str, info: dict, raw: pd.DataFrame, grid: pd.DatetimeIndex, variant: str = "reference"
) -> dict:
    """One full prior history per day. A clean interval is only a data candidate."""
    dates = grid.tz_convert(NY).date
    expected = us_equity_sessions(dates[0], dates[-1])
    blocked = excluded_dates(info)
    observed = {d["date"] for d in info["days"]}
    clean = raw.reset_index(names="time").drop_duplicates().set_index("time")
    bars = clean.loc[~clean.index.duplicated(keep=False)].reindex(grid)
    for col in ("open", "high", "low", "close"):
        bars[col] = (bars[col] * 10000).round() / 10000
    bars["volume"] = bars.volume.round()
    daily = bars.groupby(dates).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    daily["trading_day"] = daily.index
    daily["ticker"] = symbol
    configs = {s: reference_settings(s, variant) for s in ("breakout", "pivot")}
    lookbacks = {name: setup_history_sessions(cfg) for name, cfg in configs.items()}
    cb_rules = configs["breakout"].common_breakout
    rules = configs["pivot"].episodic_pivot
    cb = CommonBreakoutAdapter(
        CommonBreakoutParams(**cb_rules.model_dump(include=set(CommonBreakoutParams.__dataclass_fields__)))
    )
    ep = EpisodicPivotAdapter(
        EpisodicPivotParams(**rules.model_dump(include=set(EpisodicPivotParams.__dataclass_fields__)))
    )
    windows = []
    candidates = []
    gap_days = []
    length = 0
    for i, day in enumerate(expected):
        if str(day) not in observed or str(day) in blocked or pd.isna(daily.loc[day, "close"]):
            length = 0
            continue
        if not length:
            windows.append({"start": str(day), "first_evaluation": {}})
        length += 1
        windows[-1].update(end=str(day), sessions=length)
        for setup, count in lookbacks.items():
            if length <= count:
                continue
            windows[-1]["first_evaluation"].setdefault(setup, str(day))
            history = daily.iloc[i - count : i]
            ctx = DailyScanContext(signal_day=day, generated_at_utc=regular_close_utc(expected[i - 1]))
            item = {"strategy": setup, "data_start": str(expected[i - count]), "trade_day": str(day)}
            if setup == "breakout":
                if found := cb.compute_setups(history, ctx):
                    if contact := found[0].metadata.get("ma_contact"):
                        item["ma_contact"] = contact
                    candidates.append(item)
                continue
            gap = opening_gap_pct(daily.loc[day, "open"], history.close.iloc[-1])
            if gap < rules.min_gap_pct or not ep.compute_setups(history, ctx):
                continue
            n = rules.opening_volume_window_minutes
            volumes = bars.loc[dates == day].volume.iloc[:n]
            ratios = volumes.cumsum(skipna=False) / history.volume.tail(20).mean()
            ratio = float(ratios.iloc[-1]) if len(volumes) == n and pd.notna(ratios.iloc[-1]) else None
            reached = next(
                (
                    minute
                    for minute, value in enumerate(ratios, 1)
                    if (minute == n or rules.opening_volume_mode == "by_deadline")
                    and value >= rules.min_opening_volume_ratio
                ),
                None,
            )
            item.update(gap_pct=float(gap), opening_volume_ratio=ratio, volume_available_minute=reached)
            gap_days.append(item)
            if reached is not None:
                candidates.append(item)
    return {
        "scope": "Daily setups and pivot gates only. Universe filters, triggers, risk and fills pending.",
        "variant": variant,
        "required_sessions": lookbacks,
        "longest_sessions": max((w["sessions"] for w in windows), default=0),
        "windows": windows,
        "pivot_gap_days": gap_days,
        "candidates": candidates,
    }
