from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from backtester.config import RunConfig
from backtester.engine.algorithm.exit_engine import PositionSnapshot, evaluate_partial_exit
from backtester.engine.algorithm.QM_MVP import QM_MVP, IntradayState


def algo():
    a = QM_MVP.__new__(QM_MVP)
    a.run_config = RunConfig.model_validate(
        {
            "data": {"parquet_root": "bars/1m"},
            "universe": {"tickers": ["TEST"]},
            "period": {"start_date": "2024-01-01", "end_date": "2025-12-31"},
        }
    )
    a._bar_step_minutes = 1
    a._rth_start_minute = 570
    a._rth_end_minute = 960
    return a


def test_completed_opening_range_does_not_trigger_itself():
    t = datetime(2025, 7, 15, 9, 30)
    s = IntradayState(t.date(), 5, open_range_end_est=t + timedelta(minutes=5))
    for i in range(1, 6):
        assert s.observe(t + timedelta(minutes=i), 1, 100 + i, 97 - i) is None
    assert s.observe(t + timedelta(minutes=6), 1, 104, 95) is None
    assert s.observe(t + timedelta(minutes=7), 1, 106, 94) == 105
    assert s.open_range_high == 105 and s.running_day_low == 92


def test_exits_run_even_when_filter_rejects_entry():
    a = algo()
    a.runtime_debug = {"daily_bars": 0}
    a.daily_history = {
        "TEST": pd.DataFrame(columns=["ticker", "trading_day", "open", "high", "low", "close", "volume"])
    }
    a._precomputed_indicator_row = lambda *_: None
    a._evaluate_universe_filters = lambda **_: False
    a._trace_setup_event = lambda *args, **kwargs: None
    called = []
    a._lots_for_symbol = lambda ticker: called.append(ticker) or []
    a._on_daily_bar(
        "TEST", SimpleNamespace(EndTime=datetime(2025, 7, 15, 16), Open=5, High=6, Low=4, Close=4.99, Volume=100)
    )
    assert called == ["TEST"]


def test_opening_volume_includes_twentieth_completed_minute_only():
    a = algo()
    t = datetime(2025, 7, 15, 9, 30)
    a.opening_context_by_ticker = {}
    for i in range(1, 22):
        ctx = a._update_opening_context(
            "TEST", SimpleNamespace(Open=10, Volume=150000 if i <= 20 else 500000), t + timedelta(minutes=i)
        )
    assert a._opening_volume_first_n(ctx, 20) == 3_000_000


def test_partial_exit_uses_trading_days():
    p = PositionSnapshot("e", "TEST", 90, 100, date(2024, 6, 7), "common_breakout", 95, 95, False, "", "", 10)
    a = algo()
    assert evaluate_partial_exit(p, datetime(2024, 6, 10, 9, 31), a.run_config.setups.common_breakout) is None
    assert evaluate_partial_exit(p, datetime(2024, 6, 12, 9, 31), a.run_config.setups.common_breakout).qty == 30


@pytest.mark.parametrize(("hour", "end"), [(12, False), (13, True)])
def test_july_shortened_session(hour, end):
    a = algo()
    assert a._is_rth_time(datetime(2025, 7, 3, hour)) is (not end)


def test_next_session_after_holiday_uses_new_york_clock():
    a = algo()
    assert a._next_rth_open_utc(datetime(2025, 7, 3, 16)) == datetime(2025, 7, 7, 13, 30, tzinfo=UTC)


def test_orh_no_touch_or_missing_minute():
    start = datetime(2025, 7, 15, 9, 30)
    for missing, expected in [(False, 105), (True, None)]:
        s = IntradayState(start.date(), 5, open_range_end_est=start + timedelta(minutes=5))
        for i in range(1, 6):
            if missing and i == 2:
                continue
            assert s.observe(start + timedelta(minutes=i), 1, 105, 100) is None
        assert s.observe(start + timedelta(minutes=6), 1, 105, 100) is None
        assert s.observe(start + timedelta(minutes=7), 1, 106, 100) == expected


@pytest.mark.parametrize("setup", ["common_breakout", "episodic_pivot"])
def test_no_implicit_scale_in_across_sessions_and_pending_slots(setup):
    a = algo()
    a.positions_by_lot = {"TEST|2025-07-15|episodic_pivot|s1": object()}
    a.reserved_entry_lots = set()
    a.submitted_lot_ids = set()
    assert not a._entry_allowed("TEST", setup)
    assert a._entry_allowed("OTHER", setup)
    config = a.run_config.model_dump()
    config["setups"][setup]["allow_scale_in"] = True
    config["execution"]["max_positions"] = 2
    a.run_config = RunConfig.model_validate(config)
    assert a._entry_allowed("TEST", setup)
    a.reserved_entry_lots.add("TEST|2025-07-16|episodic_pivot|s5")
    assert not a._entry_allowed("OTHER", setup)


@pytest.mark.parametrize("step", [1, 5, 15, 60])
def test_regular_order_uses_complete_regular_bar(step):
    a = algo()
    a._bar_step_minutes = step
    t = datetime(2025, 7, 15, 9, 30)
    assert not a._is_regular_bar(t)
    assert not a._is_regular_bar(t + timedelta(minutes=step - 1))
    assert a._is_regular_bar(t + timedelta(minutes=step))


def test_no_daily_features_from_extended_hours_even_in_full_feed():
    a = algo()
    a.runtime_debug = {"daily_bars": 0}
    a.UtcTime = datetime(2025, 7, 3, 17, 0)
    a.daily_history = {
        "TEST": pd.DataFrame(columns=["ticker", "trading_day", "open", "high", "low", "close", "volume"])
    }
    a._precomputed_indicator_row = lambda *_: pytest.fail("20:00 values unavailable at 13:00")
    a._evaluate_universe_filters = lambda **_: False
    a._trace_setup_event = lambda *args, **kwargs: None
    a._lots_for_symbol = lambda ticker: []
    a._on_daily_bar(
        "TEST", SimpleNamespace(EndTime=datetime(2025, 7, 3, 13), Open=5, High=6, Low=4, Close=4.99, Volume=100)
    )
    assert a._scan_time(date(2025, 7, 3)) == datetime(2025, 7, 3, 17, 0, tzinfo=UTC)


def test_weekend_ends_at_friday_and_hourly_feed_has_time_to_liquidate():
    a = algo()
    data = a.run_config.model_dump()
    data["period"]["end_date"] = date(2025, 7, 20)
    data["data"]["parquet_root"] = "bars/60m"
    a.run_config = RunConfig.model_validate(data)
    a._bar_step_minutes = a._resolve_bar_step_minutes()
    assert a._last_session() == date(2025, 7, 18)
    assert a._bar_step_minutes == 60
    assert a._is_close_window(datetime(2025, 7, 18, 14, 30))
    assert not a._is_close_window(datetime(2025, 7, 18, 15, 30))
    assert a._is_close_window(datetime(2025, 7, 3, 11, 30))


def test_march_eligibility_is_independent_of_july():
    a = algo()
    march = date(2025, 3, 28)
    hist = pd.DataFrame(
        [
            dict(trading_day=d.date(), close=10, high=11, low=9, volume=200000)
            for d in pd.bdate_range("2025-03-01", march)
        ]
    )

    def selected(frame):
        return a._evaluate_universe_filters(
            ticker="TEST", day=march, signal_day=date(2025, 3, 31), hist=frame, close_value=10
        )

    july = pd.DataFrame(
        [
            dict(trading_day=d.date(), close=1, high=1, low=1, volume=1)
            for d in pd.bdate_range("2025-07-01", "2025-07-31")
        ]
    )
    assert selected(hist)[0]
    assert selected(hist) == selected(pd.concat([hist, july], ignore_index=True))


def test_reference_adapters_distinguish_valid_rejected_and_future_history():
    from backtester.engine.strategies.common_breakout import CommonBreakoutAdapter
    from backtester.engine.strategies.episodic_pivot import EpisodicPivotAdapter
    from backtester.models import DailyScanContext

    sessions = pd.bdate_range(end="2025-07-14", periods=80)
    rows = []
    for index, day in enumerate(sessions):
        close = 10 if index < 20 else 16
        width = 1 if index < 75 else 0.5
        rows.append(
            dict(
                ticker="TEST",
                trading_day=day.date(),
                open=close,
                high=close + width,
                low=close - width,
                close=close,
                volume=1_000_000 if index < 70 else 500_000,
            )
        )
    frame = pd.DataFrame(rows)
    ctx = DailyScanContext(signal_day=date(2025, 7, 15), generated_at_utc=datetime(2025, 7, 14, 20, tzinfo=UTC))
    for adapter in [CommonBreakoutAdapter(), EpisodicPivotAdapter()]:
        (signal,) = adapter.compute_setups(frame, ctx)
        assert signal.signal_ts_utc == ctx.generated_at_utc
        assert signal.trading_day == ctx.signal_day
        assert adapter.compute_setups(frame.tail(29), ctx) == []
        future = frame.copy()
        future.loc[79, "trading_day"] = ctx.signal_day
        with pytest.raises(ValueError, match="future"):
            adapter.compute_setups(future, ctx)
    assert not CommonBreakoutAdapter().compute_setups(frame.assign(volume=1_000_000), ctx)
    frame.loc[17, "close"] = 7
    assert not EpisodicPivotAdapter().compute_setups(frame, ctx)
