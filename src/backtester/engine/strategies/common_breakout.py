"""Common Breakout strategy adapter.

Ported from BacktesterV2/tradingsetups/common_breakout.py.
Detects consolidation patterns after impulse moves and emits breakout signals.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pandas as pd

from backtester.analysis.market_data import history_dates
from backtester.engine.strategies.base import SetupAdapter, ensure_daily_history_columns
from backtester.engine.strategies.formation import BITS, HISTORY, FormationProfile, measure, tightening
from backtester.models import DailyScanContext, SetupSignal

RULE_VERSION = "common_breakout_v3_reference"
CONTACT_VERSION = "common_breakout_v3_rising_contact"


def rule_version(settings) -> str:
    name = CONTACT_VERSION if settings.ma_alignment_mode == "rising_contact" else RULE_VERSION
    if settings.breakout_level_mode == "high_20":
        name = "common_breakout_v3_high_20"
    elif settings.breakout_level_mode == "base":
        name += "_base"
    if settings.formation_profile != "legacy":
        name = f"common_breakout_wp14_{settings.formation_profile}_{settings.breakout_level_mode}"
    if settings.formation_profile == "control" and settings.confirm_close:
        name = "common_breakout_wp17_control_high_20"
    if settings.confirm_close:
        name += "_close"
    if not settings.partial_exit_enabled:
        name += "_no_partial"
    if settings.breakeven_after_2r:
        name += "_be2r"
    return name + ("_reentry" if settings.reentry_after_stop else "")


@dataclass(frozen=True)
class CommonBreakoutParams:
    impulse_lookback_days: int = 63
    min_impulse_return_pct: float = 50.0
    min_3m_return_pct: float | None = 40.0
    consolidation_min_days: int = 10
    consolidation_max_days: int = 40
    max_consolidation_depth_pct: float = 25.0
    require_orderly_lows: bool = True
    consolidation_low_tolerance_pct: float = 2.0
    require_tightening: bool = True
    require_ma_alignment: bool = True
    ma_alignment_mode: str = "minimum"
    ma_alignment_periods: list[int] | None = None
    ma_alignment_tolerance_pct: float = 3.0
    require_volume_contraction: bool = True
    max_consolidation_volume_ratio: float = 0.7
    breakout_level_mode: str = "opening"
    confirm_close: bool = False
    reentry_after_stop: bool = False
    breakeven_after_2r: bool = False
    partial_exit_enabled: bool = True
    atr_period: int = 14
    adr_period: int = 21
    max_stop_multiple: float = 1.0
    entry_ladder_minutes: list[int] | None = None
    stop_cap_mode: str = "hard"
    rule_version: str = ""
    formation_profile: FormationProfile = "legacy"


def _safe_float(value: object) -> float | None:
    try:
        parsed = float(value)
    except Exception:
        return None
    if pd.isna(parsed):
        return None
    return parsed


def _resolve_sma_value(
    closes: pd.Series,
    period: int,
    precomputed: dict[str, float] | None,
) -> tuple[float | None, str]:
    key = f"sma_{int(period)}"
    if precomputed:
        raw = precomputed.get(key)
        if raw is not None:
            value = _safe_float(raw)
            if value is not None:
                return value, "precomputed"
    if len(closes) < period:
        return None, "missing"
    return float(closes.tail(period).mean()), "rolling"


def _rising_contact(df: pd.DataFrame, periods: list[int], length: int) -> dict | None:
    """All averages rise at the scan close. A bar must touch its own day's average."""
    if len(df) < max(periods) + max(1, length - 1):
        return None
    # Adjacent averages differ only by the incoming and outgoing close.
    if any(df.close.iloc[-1] <= df.close.iloc[-period - 1] for period in periods):
        return None
    # Compare sums in quoted decimal prices. A rolling float mean can move
    # an exact contact just outside the candle, even with cent prices.
    closes = [Decimal(str(c)) for c in df.close.tail(max(periods) + length - 1)]
    candles = list(df.tail(length)[["low", "high", "trading_day"]].itertuples(index=False, name=None))
    for period in periods:
        total = sum(closes[-period:])
        for offset, (low, high, day) in enumerate(reversed(candles)):
            if offset:
                total += closes[-period - offset] - closes[-offset]
            if Decimal(str(low)) * period <= total <= Decimal(str(high)) * period:
                return {"period": period, "day": str(day), "average": float(total / period)}
    return None


class CommonBreakoutAdapter(SetupAdapter):
    """Baseline common breakout implementation."""

    def __init__(self, params: CommonBreakoutParams | None = None) -> None:
        self.params = params or CommonBreakoutParams()

    def compute_setups(
        self, daily_history_up_to_dminus1: pd.DataFrame, ctx: DailyScanContext, *,
        evidence: dict | None = None, incomplete: set | None = None,
    ) -> list[SetupSignal]:
        ensure_daily_history_columns(daily_history_up_to_dminus1)
        df = daily_history_up_to_dminus1.sort_values("trading_day").copy()
        if df.empty:
            return []
        max_day = pd.to_datetime(df["trading_day"]).dt.date.max()
        if max_day >= ctx.signal_day:
            raise ValueError("daily history contains signal day or future data; expected <= D-1 only")

        symbol = str(df["ticker"].iloc[-1]).upper()
        p = self.params
        if p.formation_profile != "legacy" or p.breakout_level_mode == "high_20":
            selected = None
            if p.formation_profile != "legacy":
                prior = df.tail(HISTORY)
                days = tuple(pd.to_datetime(prior.trading_day).dt.date)
                if (
                    len(days) != HISTORY or days != history_dates(ctx.signal_day, HISTORY)
                    or (incomplete and not incomplete.isdisjoint(days))
                ):
                    if evidence is not None:
                        evidence.update(reason="incomplete_history", accepted=False)
                    return []
                result = measure(*(prior[name].tolist() for name in ("high", "low", "close", "volume")))
                selected = result.select(p.formation_profile)
                if evidence is not None:
                    evidence.update(
                        anchor=result.anchor, selected=selected, accepted=selected is not None,
                        failed_masks_from_4_days=result.failures,
                        anchor_failures=[k for k, bit in BITS.items() if result.failures[result.anchor - 4] & bit],
                    )
                if selected is None:
                    return []
            if len(df) < 20:
                return []
            level_days = 20 if p.breakout_level_mode == "high_20" else selected
            return [
                SetupSignal(
                    symbol=symbol,
                    setup_type="common_breakout",
                    signal_ts_utc=ctx.generated_at_utc,
                    trading_day=ctx.signal_day,
                    breakout_level=float(df.high.tail(level_days).max()),
                    stop_level=float(df.low.iloc[-1]),
                    validity_end_ts_utc=datetime.combine(
                        ctx.signal_day + timedelta(days=1), datetime.min.time(), tzinfo=UTC
                    ),
                    metadata={
                        "rule_version": p.rule_version or rule_version(p),
                        "breakout_level_mode": p.breakout_level_mode,
                        **({"cons_len": selected} if selected is not None else {}),
                        "confirm_close": p.confirm_close,
                    },
                )
            ]
        precomputed = ctx.precomputed_daily_indicators or None
        min_len = p.consolidation_max_days + 5
        if len(df) < min_len:
            return []

        found_signal: SetupSignal | None = None
        for cons_len in range(p.consolidation_min_days, p.consolidation_max_days + 1):
            if len(df) <= cons_len + 1:
                continue

            consolidation = df.iloc[-cons_len:]
            pre = df.iloc[:-cons_len]
            if len(pre) < 5:
                continue

            cons_high = float(consolidation["high"].max())
            cons_low = float(consolidation["low"].min())
            if cons_high <= 0:
                continue

            depth_pct = ((cons_high - cons_low) / cons_high) * 100.0
            if depth_pct > p.max_consolidation_depth_pct:
                continue

            # Orderly lows check: 2nd-half low must be within tolerance of 1st-half low
            if p.require_orderly_lows and cons_len >= 4:
                mid = cons_len // 2
                first_half_low = float(consolidation.iloc[:mid]["low"].min())
                second_half_low = float(consolidation.iloc[mid:]["low"].min())
                threshold = first_half_low * (1.0 - p.consolidation_low_tolerance_pct / 100.0)
                if second_half_low < threshold:
                    continue

            # Tightening check: 2nd-half range must be narrower than 1st-half range
            if p.require_tightening and cons_len >= 4:
                mid = cons_len // 2
                first_half = consolidation.iloc[:mid]
                second_half = consolidation.iloc[mid:]
                if not tightening(
                    first_half["high"].max(), first_half["low"].min(),
                    second_half["high"].max(), second_half["low"].min(),
                ):
                    continue

            # The historical reference is a one-sided floor, with no upper bound.
            ma_alignment_source = "disabled"
            contact = None
            if p.require_ma_alignment and p.ma_alignment_mode == "rising_contact":
                contact = _rising_contact(df, p.ma_alignment_periods or [10, 20], cons_len)
                if contact is None:
                    continue
                ma_alignment_source = "rising_contact"
            elif p.require_ma_alignment:
                ma_periods = p.ma_alignment_periods or [20, 50]
                last_close = float(df["close"].iloc[-1])
                ma_ok = True
                precomputed_hits = 0
                for ma_len in ma_periods:
                    ma_val, source = _resolve_sma_value(df["close"], int(ma_len), precomputed)
                    if ma_val is None:
                        ma_ok = False
                        break
                    if source == "precomputed":
                        precomputed_hits += 1
                    min_allowed = ma_val * (1.0 - p.ma_alignment_tolerance_pct / 100.0)
                    if last_close < min_allowed:
                        ma_ok = False
                        break
                if not ma_ok:
                    continue
                if precomputed_hits == len(ma_periods):
                    ma_alignment_source = "precomputed"
                elif precomputed_hits > 0:
                    ma_alignment_source = "mixed"
                else:
                    ma_alignment_source = "rolling"

            # Volume contraction: consolidation avg volume must be lower than impulse avg volume
            if p.require_volume_contraction:
                cons_avg_vol = float(consolidation["volume"].mean())
                impulse_vol_window = pre.tail(p.impulse_lookback_days)
                if not impulse_vol_window.empty:
                    impulse_avg_vol = float(impulse_vol_window["volume"].mean())
                    if impulse_avg_vol > 0 and cons_avg_vol / impulse_avg_vol > p.max_consolidation_volume_ratio:
                        continue

            impulse_window = pre.tail(p.impulse_lookback_days)
            if impulse_window.empty:
                continue

            impulse_low = float(impulse_window["low"].min())
            if impulse_low <= 0:
                continue

            cons_start_close = float(consolidation["close"].iloc[0])
            impulse_return_pct = (cons_start_close / impulse_low - 1.0) * 100.0
            if Decimal(str(cons_start_close)) * 100 < Decimal(str(impulse_low)) * (
                100 + Decimal(str(p.min_impulse_return_pct))
            ):
                continue

            # 3-month return check: current price vs 63 trading days ago
            if p.min_3m_return_pct is not None and len(df) >= 63:
                close_now = float(df["close"].iloc[-1])
                close_63d_ago = float(df["close"].iloc[-63])
                if close_63d_ago > 0 and Decimal(str(close_now)) * 100 < Decimal(str(close_63d_ago)) * (
                    100 + Decimal(str(p.min_3m_return_pct))
                ):
                    continue

            last_day = df.iloc[-1]
            signal_ts = ctx.generated_at_utc
            found_signal = SetupSignal(
                symbol=symbol,
                setup_type="common_breakout",
                signal_ts_utc=signal_ts,
                trading_day=ctx.signal_day,
                breakout_level=cons_high,
                stop_level=float(last_day["low"]),
                validity_end_ts_utc=datetime.combine(
                    ctx.signal_day + timedelta(days=1), datetime.min.time(), tzinfo=UTC
                ),
                metadata={
                    "rule_version": self.params.rule_version or rule_version(p),
                    **({"ma_contact": contact} if contact else {}),
                    "cons_len": cons_len,
                    "breakout_level_mode": p.breakout_level_mode,
                    "confirm_close": p.confirm_close,
                    "depth_pct": depth_pct,
                    "impulse_return_pct": impulse_return_pct,
                    "atr_period": p.atr_period,
                    "adr_period": p.adr_period,
                    "max_stop_multiple": p.max_stop_multiple,
                    "entry_ladder_minutes": p.entry_ladder_minutes or [1, 5, 60],
                    "stop_cap_mode": p.stop_cap_mode,
                    "ma_alignment_source": ma_alignment_source,
                },
            )
            break

        return [found_signal] if found_signal else []
