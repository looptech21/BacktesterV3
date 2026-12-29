from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from backtester.analysis.market_data import history_dates
from backtester.config import EpisodicPivotConfig, ExecutionConfig
from backtester.engine.algorithm.exit_engine import PositionSnapshot, evaluate_partial_exit
from backtester.engine.algorithm.policies import limit_entry
from backtester.engine.algorithm.QM_MVP import QM_MVP, IntradayState
from backtester.engine.strategies.common_breakout import CommonBreakoutAdapter, CommonBreakoutParams
from backtester.models import DailyScanContext


def test_risk_limits_and_split_units():
    settings = ExecutionConfig(max_position_fraction=0.3)
    assert limit_entry(10000, 1, 100, 99, 100_000, 100, settings) == 200
    assert limit_entry(10000, 1, 100, 99, 100_000, 301, settings) == 0
    assert limit_entry(197, 10, 10, 9.9, 100_000, 0, settings) == 190
    costs = ExecutionConfig(reserve_trading_costs=True)
    # 1.00 stop loss, 0.0995 slippage, 0.01 commissions per nominal share.
    n = limit_entry(1000, 1, 100, 99, 100_000, 0, costs)
    assert n * 1.1095 <= 1000 < (n + 1) * 1.1095
    assert limit_entry(10000, 10, 10, 9.9, 100_000, 0, costs) == 10 * n
    assert limit_entry(10, 1, 10, 9, 200, 0, costs) == 0


def test_partial_sale_rounds_nominal_shares():
    p = PositionSnapshot(
        "x", "ABC", 400, 5, date(2025, 7, 2), "common_breakout", 4, 4, False, "2025-07-01", "2025-07-02", 10
    )
    sale = evaluate_partial_exit(p, datetime(2025, 7, 8, 9, 31), SimpleNamespace(), share_units=40)
    assert sale.qty == 120
    p = replace(p, qty_open=40)
    assert evaluate_partial_exit(p, datetime(2025, 7, 8, 9, 31), SimpleNamespace(), share_units=40) is None


def test_overnight_reduction_does_not_double_sell_reserved_quantity():
    a = QM_MVP()
    a.runtime_experiment_id = "test"
    a._bar_step_minutes = 1
    a.pending_exit_qty_by_lot = {"a": 20}
    a.runtime_debug = {"forced_flatten_signals": 0}
    a.positions_by_lot = {
        k: SimpleNamespace(
            symbol="ABC",
            qty_open=q,
            setup_type="common_breakout",
            scan_day="2025-07-01",
            trade_day="2025-07-02",
            entry_stage=1,
            stop_mode="running_lod",
        )
        for k, q in [("a", 30), ("b", 60)]
    }
    sales = []
    a._queue_exit_intent = lambda item: sales.append(item) or True
    a._queue_forced_flatten("ABC", datetime(2025, 7, 2, 19, 58, tzinfo=UTC), "overnight_cap", keep=30)
    assert [s.qty for s in sales] == [10, 30]
    assert all(s.earliest_exec_ts_utc > s.signal_ts_utc for s in sales)


def candles(final):
    c = [100.0] * 63 + [160.0] * 30 + [151, 155, 154, 154, 154, 153, 153, 152, 152, final]
    df = pd.DataFrame(
        dict(
            ticker="ABC",
            trading_day=pd.bdate_range(end="2025-06-02", periods=103).date,
            close=c,
            open=c,
            volume=[1000] * 93 + [500] * 10,
            low=[x - 2 for x in c],
            high=[x + 2 for x in c],
        )
    )
    df.loc[93, ["low", "high"]] = [135, 160]
    return df


@pytest.mark.parametrize(("close", "expected"), [(139.9999, False), (140, True), (140.0001, True)])
def test_inclusive_40_percent(close, expected):
    adapter = CommonBreakoutAdapter(CommonBreakoutParams(consolidation_max_days=10, require_ma_alignment=False))
    ctx = DailyScanContext(signal_day=date(2025, 6, 3), generated_at_utc=datetime(2025, 6, 2, 20, tzinfo=UTC))
    assert bool(adapter.compute_setups(candles(close), ctx)) is expected


def test_simple_breakout_uses_exactly_twenty_prior_highs():
    adapter = CommonBreakoutAdapter(CommonBreakoutParams(breakout_level_mode="high_20"))
    ctx = DailyScanContext(signal_day=date(2025, 6, 3), generated_at_utc=datetime(2025, 6, 2, 20, tzinfo=UTC))
    df = candles(140)
    df.loc[82, "high"] = 200
    assert adapter.compute_setups(df, ctx)[0].breakout_level == 162
    assert not adapter.compute_setups(df.tail(19), ctx)
    df.loc[102, "trading_day"] = ctx.signal_day
    with pytest.raises(ValueError, match="signal day"):
        adapter.compute_setups(df, ctx)


def test_confirmed_breakout_and_fresh_pivot():
    first = datetime(2025, 6, 3, 9, 31)
    state = IntradayState(first.date(), 1, open_range_end_est=first)
    intent = SimpleNamespace(metadata={"breakout_level_mode": "base", "confirm_close": True}, breakout_level=105)

    def observe(i, high, close):
        return state.confirmed_trigger(first + timedelta(minutes=i), 1, high, 95, close, intent)

    assert observe(0, 100, 99) is None
    assert observe(1, 104, 104) is None
    assert observe(2, 106, 105) is None
    assert observe(3, 106, 105.5) == 105
    intent.metadata = {"require_fresh_cross": True}
    assert observe(4, 110, 99) is None
    assert observe(5, 102, 101) == 100
    assert observe(6, 102, 99) is None
    assert observe(8, 102, 101) is None


def test_pivot_uses_complete_matching_windows_only():
    with pytest.raises(ValueError, match="completed regular"):
        EpisodicPivotConfig(opening_volume_mode="by_deadline", opening_volume_basis="same_window")
    a = QM_MVP()
    a._bar_step_minutes = 5
    a.opening_context_by_ticker = {}
    a.daily_history = {
        "ABC": pd.DataFrame(
            {
                "trading_day": [*history_dates(date(2025, 6, 3), 20), date(2025, 6, 3)],
                "close": 10,
                "opening_volume": [100] * 20 + [1e7],
                "volume": 1000,
            }
        )
    }
    intent = SimpleNamespace(
        metadata={
            "opening_volume_basis": "same_window",
            "opening_volume_window_minutes": 10,
            "min_gap_pct": 10,
            "min_opening_volume_ratio": 1,
        }
    )

    def check(minute):
        return a._evaluate_ep_activation_proxy(
            ticker="ABC",
            intent=intent,
            now_est=datetime(2025, 6, 3, 9, minute),
            bar=SimpleNamespace(Open=11, Volume=50),
        )

    assert check(35)["status"] == "pending"
    assert check(40)["status"] == "pass"
    assert check(45)["evidence"]["opening_volume_ratio"] == 1
    a.daily_history["ABC"].loc[0, "opening_volume"] = float("nan")
    assert check(50)["code"] == "EP_WINDOW_HISTORY_MISSING"
