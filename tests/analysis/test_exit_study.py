import hashlib
from datetime import date

import pandas as pd
import pytest

from backtester.analysis.minute_audit import NY, regular_minutes
from backtester.config import RunConfig
from scripts.study_exits import (
    load_minutes,
    missed_moves,
    position_diagnostics,
    protect_after_close,
    verify_account,
    verify_daily_exit,
    verify_reentries,
)


def bars(times, closes):
    idx = pd.DatetimeIndex(times, tz=NY)
    df = pd.DataFrame({"close": closes}, index=idx, dtype=float)
    df["low"], df["high"] = df.close, df.close
    return df


def fill(df, i, qty, price, reason=""):
    return {
        "signal_ts_utc": str(df.index[i - 1].tz_convert("UTC")),
        "fill_ts_utc": str(df.index[i].tz_convert("UTC")),
        "role": "entry" if qty > 0 else "exit",
        "qty": abs(qty),
        "fill_quantity": qty,
        "fill_price": price,
        "fee": 1,
        "setup_lot_id": "ABC",
        "setup_type": "common_breakout",
        "stop_price": 99 if qty > 0 else None,
        "exit_reason": reason,
    }


@pytest.fixture
def config(tmp_path):
    return RunConfig.model_validate(
        {
            "data": {"parquet_root": tmp_path / "bars/1m"},
            "period": {"start_date": "2025-07-02", "end_date": "2025-07-08"},
            "universe": {"tickers": ["ABC"]},
        }
    )


def test_verify_minute_grid_and_source_hash(tmp_path):
    day = date(2025, 7, 3)
    grid = regular_minutes(day, day)
    df = pd.DataFrame(dict(symbol="ABC", ts_utc=grid, open=100, high=101, low=99, close=100, volume=2))
    file = tmp_path / "input.parquet"
    df.to_parquet(file)
    item = dict(symbol="ABC", path=str(file), sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    info = dict(
        unreadable_years=[],
        splits=[],
        affected_days=0,
        missing_sessions=[],
        adjusted_units=False,
        last_bar_utc="2025-07-03T17:00:00Z",
    )
    quality = dict(
        source_minutes=1,
        lean_feed_scope="rth",
        split_adjustment_mode="none",
        inputs=[item],
        errors=[],
        preflight=dict(errors=[], symbols={"ABC": info}),
    )
    data = load_minutes(quality, "ABC", day, day)
    assert len(data) == 210 and data.index[0].minute == 31 and data.index[-1].hour == 13
    df.drop(index=5).to_parquet(file)
    with pytest.raises(ValueError, match="Input changed"):
        load_minutes(quality, "ABC", day, day)
    item["sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="minute grid"):
        load_minutes(quality, "ABC", day, day)


def test_one_position_includes_partial_fees_excludes_entry_wick(config):
    df = bars(pd.date_range("2025-07-02 09:31", periods=7, freq="min"), [100, 100, 102, 102, 101, 100.2, 100.1])
    df.iloc[1, df.columns.get_loc("high")] = 110
    df.iloc[5, df.columns.get_loc("low")] = 100
    rows = [
        fill(df, 1, 100, 100),
        fill(df, 3, -30, 102, "partial_exit_day_3"),
        fill(df, 6, -70, 100.1, "intraday_stop"),
    ]
    position = position_diagnostics(df, rows, dict(trigger_price=101, sizing_price=101), config)
    assert position["below_trigger"] and position["net"] == pytest.approx(64)
    assert position["mfe_r"] == 2 and position["active_stop"] == 100
    assert position["exit_qty"] == 70 and position["initial_risk"] == 100
    assert not position["touch"]["close_confirms"] and position["after_exit"]["d1_pct"] is None
    df.iloc[4, df.columns.get_loc("low")] = 99
    with pytest.raises(ValueError, match="first stop touch"):
        position_diagnostics(df, rows, dict(trigger_price=101, sizing_price=101), config)
    with pytest.raises(ValueError, match="complete chronological"):
        position_diagnostics(df, rows[:-1], {}, config)


def test_protection_uses_prior_close_real_remaining_qty_and_next_minute(config):
    df = bars(
        [
            "2025-07-03 12:56",
            "2025-07-03 12:57",
            "2025-07-03 12:58",
            "2025-07-03 12:59",
            "2025-07-03 13:00",
            "2025-07-07 09:31",
            "2025-07-07 09:32",
            "2025-07-07 09:33",
            "2025-07-07 09:34",
        ],
        [100, 100, 103, 103, 102, 100, 98, 97, 96],
    )
    rows = [fill(df, 1, 100, 100), fill(df, 3, -20, 103, "overnight_cap"), fill(df, 8, -80, 96, "intraday_stop")]
    change = protect_after_close(df, rows, config.execution)
    assert change["qty"] == 80 and change["exit"].startswith("2025-07-07 09:32")
    assert change["net"] == pytest.approx(20 * 103 + 80 * 98 * 0.9995 - 100 * 100 - 3)
    # The earlier intraday high alone cannot raise tomorrow's stop.
    df.loc[df.index[4], "close"] = 101.99
    assert protect_after_close(df, rows, config.execution)["status"] == "not_active"


def test_original_order_takes_priority(config):
    df = bars(
        ["2025-07-03 12:58", "2025-07-03 12:59", "2025-07-03 13:00", "2025-07-07 09:31", "2025-07-07 09:32"],
        [100, 100, 103, 99, 98],
    )
    rows = [fill(df, 1, 100, 100), fill(df, 4, -100, 98, "intraday_stop")]
    assert protect_after_close(df, rows, config.execution)["status"] == "original_order_priority"


def test_daily_exit_uses_completed_days_and_pivot_switch():
    df = bars(["2025-07-02 15:58", "2025-07-02 15:59", "2025-07-02 16:00", "2025-07-03 09:31"], [100, 100, 98, 97])
    rows = [fill(df, 1, 100, 100), fill(df, 3, -100, 97, "daily_ma_exit")]
    hist = [dict(trading_day="2025-07-01", close=100)]
    verify_daily_exit(df, rows, hist, 2)
    rows[0]["setup_type"] = "episodic_pivot"
    with pytest.raises(ValueError, match="Unexpected daily"):
        verify_daily_exit(df, rows, hist, 2)
    hist[0]["close"] = 101
    verify_daily_exit(df, rows, hist, 2)
    with pytest.raises(ValueError, match="Future"):
        verify_daily_exit(df, rows, [dict(trading_day="2025-07-02", close=101)], 2)


def test_missed_days_are_per_session_and_right_censored():
    days = ["2025-07-02", "2025-07-03", "2025-07-07", "2025-07-08", "2025-07-09", "2025-07-10"]
    df = bars([f"{d} 09:{m}" for d in days for m in range(31, 37)], [100] * 18 + [110] * 18)
    pos = [{"entry": "2025-07-03 10:00", "exit": "2025-07-07 10:00"}]
    decisions = [{"trade_day": days[0], "final_reason_code": "STOP_CAP_BREACH"}] * 3
    labels = missed_moves(df, pos, decisions, [])
    assert labels[0]["missed"] and labels[0]["reasons"] == {"STOP_CAP_BREACH": 3}
    assert [row["status"] for row in labels[:3]] == ["no_entry", "bought", "carried"]
    assert [row["missed"] for row in labels[1:]] == [False, False, None, None, None]


def test_daily_account_requires_matching_intermediate_mark(config):
    df = bars(["2025-07-02 09:31", "2025-07-02 09:32", "2025-07-02 16:00", "2025-07-03 09:31"], [100, 100, 110, 101])
    rows = [fill(df, 1, 100, 100), fill(df, 3, -100, 101, "daily_ma_exit")]
    metrics = dict(portfolio_status="complete", equity_curve=[100999, 100098], net_pnl=98, portfolio_net_pnl=98)
    verify_account(df, rows, metrics, config)
    metrics["equity_curve"][0] += 1
    with pytest.raises(ValueError, match="Portfolio"):
        verify_account(df, rows, metrics, config)


def test_entry_through_stop_must_be_closed_and_has_no_r_multiple(config):
    df = bars(pd.date_range("2025-07-02 09:31", periods=3, freq="min"), [100, 98, 97])
    rows = [fill(df, 1, 100, 98), fill(df, 2, -100, 97, "entry_at_or_below_stop")]
    order = {"trigger_price": 100, "sizing_price": 100}
    result = position_diagnostics(df, rows, order, config)
    assert result["net"] == -102
    assert result["initial_risk"] is None and result["net_r"] is None
    rows[-1]["exit_reason"] = "intraday_stop"
    with pytest.raises(ValueError, match="immediate liquidation"):
        position_diagnostics(df, rows, order, config)


def test_check_retry_uses_the_new_opening_range_and_completed_close(config):
    data = config.model_dump()
    data["setups"]["common_breakout"]["reentry_after_stop"] = True
    config = RunConfig.model_validate(data)
    df = bars(
        ["2025-07-03 10:00", "2025-07-03 10:01", "2025-07-03 10:02"] + [f"2025-07-07 09:{m}" for m in range(31, 38)],
        [100, 101, 98, 99, 102, 103, 101, 102, 104, 100],
    )
    entry = dict(fill(df, 9, 100, 100), order_id=3)
    lots = {"ABC": [fill(df, 1, 100, 101), fill(df, 2, -100, 98, "intraday_stop")], "ABC|retry": [entry]}
    trace = [
        dict(
            event_type="candidate_created",
            setup_lot_id="ABC|retry",
            setup_type="common_breakout",
            scan_day="2025-07-03",
            trade_day="2025-07-07",
            entry_stage=5,
            reentry_of="ABC",
        )
    ]
    orders = {3: {"trigger_price": 103}}
    assert verify_reentries(df, lots, trace, orders, config) == {"ABC|retry": "ABC"}
    df.loc[df.index[8], "close"] = 103
    with pytest.raises(ValueError, match="Unconfirmed"):
        verify_reentries(df, lots, trace, orders, config)
    with pytest.raises(ValueError, match="Unlinked"):
        verify_reentries(df, lots, [], orders, config)
