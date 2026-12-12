from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from backtester.config import RunConfig
from backtester.engine.algorithm.QM_MVP import QM_MVP
from backtester.engine.algorithm.exit_engine import (
    PositionSnapshot,
    evaluate_intraday_stop,
    evaluate_partial_exit,
)
from backtester.models import OrderIntent


def _make_config(parquet_root: str) -> RunConfig:
    return RunConfig.model_validate(
        {
            "run_name": "algo_helper_test",
            "period": {"start_date": "2024-01-01", "end_date": "2024-01-31"},
            "data": {"parquet_root": parquet_root},
            "universe": {"mode": "custom_list", "tickers": ["TSLA"]},
            "output": {"dir": "/tmp/backtester_v3_test"},
        }
    )


def test_bar_step_minutes_resolved_from_parquet_root() -> None:
    cases = {
        "/tmp/dataset/bars/1m": 1,
        "/tmp/dataset/bars/5m": 5,
        "/tmp/dataset/bars/15m": 15,
        "/tmp/dataset/bars/1h": 60,
        "/tmp/dataset/unknown": 1,
    }
    for root, expected in cases.items():
        algo = QM_MVP.__new__(QM_MVP)
        algo.run_config = _make_config(root)
        assert algo._resolve_bar_step_minutes() == expected


def test_rth_gate_boundaries() -> None:
    algo = QM_MVP.__new__(QM_MVP)
    algo._rth_start_minute = 9 * 60 + 30
    algo._rth_end_minute = 16 * 60

    assert algo._is_rth_time(datetime(2024, 1, 2, 9, 29), include_end=False) is False
    assert algo._is_rth_time(datetime(2024, 1, 2, 9, 30), include_end=False) is True
    assert algo._is_rth_time(datetime(2024, 1, 2, 15, 59), include_end=False) is True
    assert algo._is_rth_time(datetime(2024, 1, 2, 16, 0), include_end=False) is False
    assert algo._is_rth_time(datetime(2024, 1, 2, 16, 0), include_end=True) is True


def test_intent_delay_uses_bar_step() -> None:
    algo = QM_MVP.__new__(QM_MVP)
    algo._bar_step_minutes = 15
    assert algo._intent_delay() == timedelta(minutes=15)

    algo._bar_step_minutes = 0
    assert algo._intent_delay() == timedelta(minutes=1)


def test_order_tag_round_trip_preserves_setup_lot_id_with_pipes() -> None:
    now = datetime(2024, 1, 2, 14, 30, tzinfo=timezone.utc)
    intent = OrderIntent(
        experiment_id="exp",
        symbol="TSLA",
        side="BUY",
        order_type="MARKET",
        signal_ts_utc=now,
        created_ts_utc=now,
        earliest_exec_ts_utc=now,
        qty=10,
        metadata={
            "role": "entry",
            "setup_type": "common_breakout",
            "trade_day": "2024-01-02",
            "scan_day": "2024-01-02",
            "setup_lot_id": "TSLA|2024-01-02|common_breakout|s1",
            "entry_stage": 1,
            "stop_mode": "running_lod",
        },
    )

    tag = QM_MVP._build_order_tag(intent)
    parsed = QM_MVP._parse_order_tag(tag)
    assert parsed.get("setup_lot_id") == "TSLA|2024-01-02|common_breakout|s1"


def test_order_tag_parser_supports_legacy_plain_payloads() -> None:
    legacy_tag = (
        "b3v1|role=entry|side=BUY|symbol=TSLA|setup_type=common_breakout|"
        "signal_ts_utc=2024-01-02T14:30:00%2B00:00|trade_day=2024-01-02|"
        "scan_day=2024-01-02|setup_lot_id=TSLA|entry_stage=1|stop_mode=running_lod"
    )
    parsed = QM_MVP._parse_order_tag(legacy_tag)
    assert parsed.get("symbol") == "TSLA"
    assert parsed.get("setup_type") == "common_breakout"


def test_exit_engine_intraday_stop_uses_bar_step_minutes() -> None:
    position = PositionSnapshot(
        experiment_id="exp",
        symbol="TSLA",
        qty_open=100,
        entry_avg_price=100.0,
        entry_day=date(2024, 1, 2),
        setup_type="common_breakout",
        initial_stop=95.0,
        dynamic_stop=98.0,
        partial_done=False,
        scan_day="2024-01-02",
        trade_day="2024-01-02",
        trailing_ma_days=10,
    )
    bar = SimpleNamespace(Low=97.5)
    now_utc = datetime(2024, 1, 3, 15, 35, tzinfo=timezone.utc)

    intent = evaluate_intraday_stop(position, bar, now_utc, bar_step_minutes=5)
    assert intent is not None
    assert intent.signal_ts_utc == now_utc
    assert intent.earliest_exec_ts_utc == now_utc + timedelta(minutes=5)


def test_exit_engine_partial_exit_uses_bar_step_minutes() -> None:
    position = PositionSnapshot(
        experiment_id="exp",
        symbol="TSLA",
        qty_open=90,
        entry_avg_price=100.0,
        entry_day=date(2024, 1, 1),
        setup_type="common_breakout",
        initial_stop=95.0,
        dynamic_stop=98.0,
        partial_done=False,
        scan_day="2024-01-01",
        trade_day="2024-01-01",
        trailing_ma_days=10,
    )
    now_est = datetime(2024, 1, 8, 14, 30, tzinfo=timezone.utc)
    config = SimpleNamespace(partial_exit_day=3, partial_exit_fraction=0.5, partial_exit_time="any_bar")

    intent = evaluate_partial_exit(position, now_est, config, bar_step_minutes=15)
    assert intent is not None
    assert intent.earliest_exec_ts_utc == intent.signal_ts_utc + timedelta(minutes=15)


def test_process_exit_rules_skips_outside_rth_when_exit_scope_rth_only() -> None:
    algo = QM_MVP.__new__(QM_MVP)
    algo._exit_session_scope = "rth_only"
    algo._is_rth_time = lambda now_est, include_end=True: False
    touched = {"called": False}

    def _lots_for_symbol(*args, **kwargs):
        touched["called"] = True
        return []

    algo._lots_for_symbol = _lots_for_symbol

    algo._process_exit_rules(
        data=SimpleNamespace(Bars={}),
        now_est=datetime(2024, 1, 2, 8, 0, tzinfo=timezone.utc),
        now_utc=datetime(2024, 1, 2, 13, 0, tzinfo=timezone.utc),
    )

    assert touched["called"] is False


def test_on_data_allows_extended_hours_exit_when_exit_scope_full() -> None:
    class _Queue:
        def __init__(self, intents):
            self._intents = list(intents)
            self.enqueued = []

        def pop_ready(self, _now):
            out = list(self._intents)
            self._intents = []
            return out

        def enqueue(self, intent):
            self.enqueued.append(intent)

    now_est = datetime(2024, 1, 2, 8, 0, tzinfo=timezone.utc)
    now_utc = datetime(2024, 1, 2, 13, 0, tzinfo=timezone.utc)
    defer_to = datetime(2024, 1, 2, 14, 30, tzinfo=timezone.utc)

    entry_intent = OrderIntent(
        experiment_id="exp",
        symbol="TSLA",
        side="BUY",
        order_type="MARKET",
        signal_ts_utc=now_utc,
        created_ts_utc=now_utc,
        earliest_exec_ts_utc=now_utc,
        qty=10,
        metadata={"role": "entry"},
    )
    exit_intent = OrderIntent(
        experiment_id="exp",
        symbol="TSLA",
        side="SELL",
        order_type="MARKET",
        signal_ts_utc=now_utc,
        created_ts_utc=now_utc,
        earliest_exec_ts_utc=now_utc,
        qty=10,
        metadata={"role": "exit"},
    )

    algo = QM_MVP.__new__(QM_MVP)
    algo.Time = now_est
    algo.UtcTime = now_utc
    algo.current_day = now_est.date()
    algo.pending_symbols = set()
    algo.blocked_lot_ids_today = set()
    algo.submitted_lot_ids = set()
    algo.opening_context_by_ticker = {}
    algo._sorted_intents_by_day = {}
    algo._exit_session_scope = "full"
    algo._order_session_scope = "rth_only"
    algo._is_rth_time = lambda _now, include_end=True: False
    algo._next_rth_open_utc = lambda _now: defer_to
    algo._process_exit_rules = lambda data, now_est, now_utc: None
    algo._process_entry_rules = lambda data, now_est, now_utc: None
    submitted: list[OrderIntent] = []
    algo._submit_order_intent = lambda intent, _now: submitted.append(intent)
    queue = _Queue([entry_intent, exit_intent])
    algo.order_queue = queue

    algo.OnData(SimpleNamespace())

    assert len(submitted) == 1
    assert str(submitted[0].metadata.get("role")) == "exit"
    assert len(queue.enqueued) == 1
    assert str(queue.enqueued[0].metadata.get("role")) == "entry"
    assert queue.enqueued[0].earliest_exec_ts_utc == defer_to
    assert bool(queue.enqueued[0].metadata.get("deferred_outside_rth")) is True
