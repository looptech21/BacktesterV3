from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from backtester.config import RunConfig
from backtester.engine.algorithm.exit_engine import evaluate_partial_exit, reached_two_r
from backtester.engine.algorithm.QM_MVP import QM_MVP, IntradayState, PositionState
from backtester.engine.market_check import validate_settings
from backtester.engine.strategies.common_breakout import rule_version as breakout_version
from backtester.engine.strategies.episodic_pivot import rule_version as pivot_version
from backtester.models import DailyScanContext

THU = date(2025, 7, 3)
MON = date(2025, 7, 7)
PARENT = "ABC|2025-07-03|episodic_pivot|s1"


def algorithm(**pivot):
    a = QM_MVP()
    a.run_config = RunConfig.model_validate(
        {
            "period": {"start_date": "2025-07-01", "end_date": "2025-07-18"},
            "data": {"parquet_root": "bars/1m"},
            "universe": {"tickers": ["ABC"]},
            "setups": {
                "common_breakout": {"enabled": False, "partial_exit_enabled": False},
                "episodic_pivot": {"reentry_after_stop": True, "breakeven_after_2r": True, **pivot},
            },
        }
    )
    a.runtime_experiment_id = "case"
    a._bar_step_minutes = 1
    a._exit_session_scope = "rth_only"
    a._rth_start_minute = 570
    a._rth_end_minute = 960
    a.symbol_map = {"ABC": "ABC"}
    a.positions_by_lot = {}
    a.pending_symbols = {"ABC"}
    a.pending_intents_by_day = {}
    a._sorted_intents_by_day = {}
    a.submitted_lot_ids = set()
    a.reserved_entry_lots = set()
    a.pending_exit_qty_by_lot = {}
    a.runtime_debug = {"setups_generated": 0, "intents_created": 0, "intraday_stop_signals": 0}
    a.stopped_entries = {}
    a.setup_trace_events = []
    a.ep_adapter = Mock()
    a.ep_adapter.compute_setups.return_value = []
    a._evaluate_universe_filters = Mock(return_value=True)
    a._queue_exit_intent = Mock(return_value=True)
    return a


def position(key=PARENT):
    return PositionState(
        key,
        "ABC",
        20,
        100,
        THU,
        "episodic_pivot",
        1,
        "running_lod_at_entry",
        99,
        99,
        False,
        "2025-07-02",
        str(THU),
        20,
        "2025-07-03T14:00:00Z",
        rule_version="pivot_reentry",
    )


def stopped(a, key=PARENT, qty=20, day=THU, reason="intraday_stop"):
    if key not in a.positions_by_lot:
        a.positions_by_lot[key] = position(key)
    a._apply_exit_fill("ABC", qty, {"setup_lot_id": key, "exit_reason": reason}, fill_day=day)


def history():
    return pd.DataFrame([{"trading_day": THU, "high": 105.0, "close": 102.0}])


def test_next_session_only_one_confirmed_retry_across_holiday():
    a = algorithm()
    stopped(a, qty=12)
    assert not a.stopped_entries
    stopped(a, qty=8)
    a._scan_daily_history("ABC", THU, history(), datetime(2025, 7, 3, 17, tzinfo=UTC))
    (retry,) = a.pending_intents_by_day[MON]
    assert retry.metadata["setup_lot_id"] == "ABC|2025-07-07|episodic_pivot|s5|retry"
    assert retry.metadata["reentry_of"] == PARENT and retry.metadata["entry_stage"] == 5
    assert retry.metadata["stop_mode"] == "running_lod_at_entry"
    assert retry.metadata["rule_version"] == "pivot_reentry_retry5"
    start = datetime(2025, 7, 7, 9, 30)
    state = IntradayState(MON, 5, open_range_end_est=start + timedelta(minutes=5))
    assert state.confirmed_trigger(start + timedelta(minutes=5), 5, 103, 101, 102, retry) is None
    assert state.confirmed_trigger(start + timedelta(minutes=10), 5, 106, 100, 105, retry) is None
    assert state.confirmed_trigger(start + timedelta(minutes=15), 5, 107, 101, 106, retry) == 105
    assert state.running_day_low == 100
    a._scan_daily_history("ABC", MON, history(), datetime(2025, 7, 7, 20, tzinfo=UTC))
    assert not a.pending_intents_by_day[date(2025, 7, 8)]
    ctx = DailyScanContext(signal_day=MON, generated_at_utc=datetime(2025, 7, 3, 17, tzinfo=UTC))
    with pytest.raises(ValueError, match="completed previous"):
        a._reentry_signals("ABC", THU, history().assign(trading_day=MON), ctx)


@pytest.mark.parametrize(
    "changes",
    [
        {"key": PARENT + "|retry"},
        {"day": MON},
        {"reason": "daily_ma_exit"},
        {"reason": "entry_at_or_below_stop"},
        {"reason": "overnight_cap"},
        {"reason": "force_flatten_end"},
    ],
)
def test_no_repeat_chain_or_unrelated_exit(changes):
    a = algorithm()
    stopped(a, **changes)
    assert not a.stopped_entries


def test_reentry_does_not_bypass_listing_or_pyramid():
    a = algorithm(allow_scale_in=True)
    stopped(a)
    a._evaluate_universe_filters.return_value = (False, "UNIVERSE_DELISTED", {})
    a._scan_daily_history("ABC", THU, history(), datetime(2025, 7, 3, 17, tzinfo=UTC))
    assert not a.pending_intents_by_day
    assert a.setup_trace_events[-1]["reason_code"] == "UNIVERSE_DELISTED"
    a.submitted_lot_ids.add(PARENT)
    assert not a._entry_allowed("ABC", "episodic_pivot", reentry=True)
    a.submitted_lot_ids = {PARENT + "|retry"}
    assert not a._entry_allowed("ABC", "episodic_pivot")


def test_two_r_is_armed_by_regular_close_only_and_effective_next_session():
    assert reached_two_r(1.1, 1.0, 1.3)
    assert not reached_two_r(1.1, 1.0, 1.2999)
    assert not reached_two_r(1, 1, 10)
    a = algorithm()
    p = position()
    a.positions_by_lot[PARENT] = p
    a._evaluate_position_close("ABC", THU, history().assign(close=101.99))
    assert p.breakeven_armed_on is None
    a._evaluate_position_close("ABC", THU, history())
    assert p.breakeven_armed_on == THU and p.dynamic_stop == 99
    data = SimpleNamespace(Bars={"ABC": SimpleNamespace(Low=99.5, Close=102)})
    a._process_exit_rules(data, datetime(2025, 7, 3, 13), datetime(2025, 7, 3, 17, tzinfo=UTC))
    a._queue_exit_intent.assert_not_called()
    now = datetime(2025, 7, 7, 13, 31, tzinfo=UTC)
    a._process_exit_rules(data, datetime(2025, 7, 7, 9, 31), now)
    assert p.dynamic_stop == 100
    (intent,) = a._queue_exit_intent.call_args.args
    assert intent.signal_ts_utc == now and intent.earliest_exec_ts_utc == now + timedelta(minutes=1)
    assert a.setup_trace_events[-1]["armed_on"] == "2025-07-03"


def test_trend_only_and_rule_versions():
    a = algorithm()
    p = position()
    p.setup_type = "common_breakout"
    opts = a.run_config.setups
    assert evaluate_partial_exit(a._position_snapshot(p), datetime(2025, 7, 10, 9, 31), opts.common_breakout) is None
    assert breakout_version(opts.common_breakout).endswith("_no_partial")
    assert pivot_version(opts.episodic_pivot).endswith("_be2r_reentry")
    data = a.run_config.model_dump()
    data["data"]["parquet_root"] = "bars/15m"
    data["setups"]["episodic_pivot"]["entry_ladder_minutes"] = [60]
    with pytest.raises(ValueError, match="five-minute"):
        validate_settings(RunConfig.model_validate(data), ["ABC"])
