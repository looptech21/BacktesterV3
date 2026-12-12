"""Hand-computed LEAN event sequences independent of strategy discovery and disk data."""

import json
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from backtester.engine.algorithm.exit_engine import evaluate_partial_exit
from backtester.engine.algorithm.order_queue import OrderQueue
from backtester.engine.algorithm.QM_MVP import QM_MVP
from backtester.engine.trade_matcher import match_trades_fifo
from backtester.models import OrderIntent

NOW = datetime(2025, 7, 18, 13, 30, tzinfo=UTC)
STEP = timedelta(minutes=5)


def _fill(order, signed_qty, fee, *, lot="L", event=2):
    return {
        "experiment_id": "test",
        "symbol": "QBTS",
        "order_id": order,
        "order_event_id": event,
        "setup_lot_id": lot,
        "role": "entry" if signed_qty > 0 else "exit",
        "side": "BUY" if signed_qty > 0 else "SELL",
        "qty": abs(signed_qty),
        "fill_quantity": signed_qty,
        "fill_price": 100.0,
        "fill_ts_utc": (NOW + order * STEP).isoformat(),
        "fee": fee,
    }


@pytest.mark.parametrize(
    ("fills", "amounts"),
    [
        ([_fill(1, 100, 10), _fill(2, -40, 4), _fill(3, -60, 6)], [(4, 4), (6, 6)]),
        (
            [_fill(1, 40, 4), _fill(1, 60, 6, event=3), _fill(2, -70, 7), _fill(3, -30, 3)],
            [(4, 4), (3, 3), (3, 3)],
        ),
    ],
)
def test_fees_are_conserved_per_entry_and_exit_fill(fills, amounts):
    result = match_trades_fifo(fills)
    assert sum(t["pnl_net"] for t in result.trades) == -20
    assert [(t["entry_fee"], t["exit_fee"]) for t in result.trades] == amounts
    assert sum(t["qty"] for t in result.trades) == 100
    assert result.violations == []
    assert result.open_lots == []


def test_open_lots_retain_unallocated_fees_and_event_ids():
    fills = [_fill(1, 3, 1), _fill(1, 9, 4, event=3), _fill(2, -1, 1)]
    result = match_trades_fifo(fills)
    assert result.num_open_lots_end == 2
    assert result.open_qty_end == 11
    assert [lot["remaining_qty"] for lot in result.open_lots] == [2, 9]
    assert [lot["entry_order_event_id"] for lot in result.open_lots] == [2, 3]
    assert result.trades[0]["entry_fee"] + result.open_lots[0]["remaining_entry_fee"] == 1
    result = match_trades_fifo([*fills, _fill(3, -11, 2)])
    assert sum(t["entry_fee"] for t in result.trades) == 5
    assert sum(t["exit_fee"] for t in result.trades) == 3
    assert sum(t["pnl_net"] for t in result.trades) == pytest.approx(-8)


def test_mixed_and_explicit_lots_do_not_cross_match_when_target_exhausted():
    fills = [_fill(1, 10, 1), _fill(2, 20, 2, lot="B"), _fill(3, -23, 2.3, lot="B")]
    result = match_trades_fifo(fills)
    assert result.trades[0]["entry_order_id"] == 2
    assert result.open_qty_end == 10
    assert len(result.violations) == 1
    assert result.violations[0]["remaining_unmatched_qty"] == 3
    assert result.violations[0]["remaining_unmatched_fee"] == pytest.approx(0.3)


def test_repeated_event_is_flagged_without_rebooking():
    entry = _fill(1, 100, 1)
    result = match_trades_fifo([entry, entry.copy(), _fill(2, -100, 1)])
    assert result.violations[0]["reason"] == "duplicate_order_event"
    assert result.open_qty_end == 0


def test_slippage_is_accounted_for_once_in_the_fill_price():
    fills = [
        dict(_fill(1, 100, 10), fill_price=100.05, slippage=5),
        dict(_fill(2, -40, 4), fill_price=99.95, slippage=2),
        dict(_fill(3, -60, 6), fill_price=99.95, slippage=3),
    ]
    partial = match_trades_fifo(fills[:2])
    assert partial.open_lots[0]["remaining_entry_slippage"] == 3
    result = match_trades_fifo(fills)
    assert [t["slippage"] for t in result.trades] == [4, 6]
    assert sum(t["pnl_before_slippage"] for t in result.trades) == pytest.approx(0)
    assert sum(t["pnl_gross"] for t in result.trades) == pytest.approx(-10)
    assert sum(t["pnl_net"] for t in result.trades) == pytest.approx(-30)


def test_external_fee_checker_accepts_split_exit(tmp_path):
    fills = [_fill(1, 100, 10), _fill(2, -40, 4), _fill(3, -60, 6)]
    result = match_trades_fifo(fills)
    stages = [{"stage": name, "status": "ok"} for name in ("convert", "lean", "parse", "match", "metrics")]
    stages[3]["detail"] = {
        "num_open_lots_end": result.num_open_lots_end,
        "violations_count": len(result.violations),
        "num_fills": result.num_fills,
        "num_closed_trades": result.num_closed_trades,
    }
    manifest = {"experiment_id": "test", "status": "ok", "stages": stages}
    (tmp_path / "run_manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "trades.json").write_text(json.dumps(result.trades))
    (tmp_path / "lean_fills_raw.json").write_text(json.dumps(fills))
    script = Path(__file__).resolve().parents[2] / "scripts" / "check_run_fees.py"
    subprocess.run([sys.executable, "-I", "-B", script, tmp_path], check=True)


def _algo():
    algo = QM_MVP.__new__(QM_MVP)
    algo.Time = datetime(2025, 7, 18, 9, 30)
    algo.UtcTime = NOW
    algo.runtime_experiment_id = "test"
    algo.runtime_debug = dict.fromkeys(
        [
            "orders_submitted", "entry_fills", "exit_fills", "position_underflow_blocked",
            "order_intents_enqueued", "exit_orders_enqueued", "partial_exit_signals", "intraday_stop_signals",
        ],
        0,
    )
    algo.order_queue = OrderQueue()
    algo._bar_step_minutes = 5
    algo._exit_session_scope = "full"
    algo.symbol_map = {"QBTS": "QBTS"}
    algo.order_meta = {}
    algo.positions_by_lot = {}
    algo.pending_exit_qty_by_lot = {}
    algo.pending_symbols = set()
    algo.submitted_lot_ids = set()
    algo.fill_events = []
    algo.run_config = SimpleNamespace(
        execution=SimpleNamespace(force_flatten_on_end=False, allow_overnight=True, slippage_bps=0),
        setups=SimpleNamespace(
            common_breakout=SimpleNamespace(partial_exit_day=3, partial_exit_fraction=0.4, partial_exit_time="open")
        ),
    )
    return algo


def _intent(qty=100, *, role="entry", reason="", lot="L"):
    return OrderIntent(
        experiment_id="test",
        symbol="QBTS",
        side="BUY" if role == "entry" else "SELL",
        order_type="MARKET",
        signal_ts_utc=NOW - STEP,
        created_ts_utc=NOW - STEP,
        earliest_exec_ts_utc=NOW,
        qty=qty,
        stop_price=15.75 if role == "entry" else None,
        metadata={
            "role": role, "setup_type": "common_breakout", "setup_lot_id": lot, "entry_stage": 1,
            "trade_day": "2025-07-14", "trailing_ma_days": 23, "exit_reason": reason, "rule_version": "v2",
        },
    )


def _event(order, qty, *, status=3, event=2, price=16, fee=1):
    return SimpleNamespace(
        OrderId=order, Id=event, Symbol="QBTS", FillQuantity=qty, Status=status,
        FillPrice=price, UtcTime=NOW, OrderFee=SimpleNamespace(Value=SimpleNamespace(Amount=fee, Currency="USD")),
    )


def _submit(algo, order, intent):
    algo.MarketOrder = lambda *_: SimpleNamespace(OrderId=order)
    algo._submit_order_intent(intent, NOW)


def test_partial_fill_then_final_fill_survive_full_exit():
    algo = _algo()
    _submit(algo, 1, _intent())
    algo.OnOrderEvent(_event(1, 40, status=2, fee=4))
    algo.OnOrderEvent(_event(1, 60, event=3, fee=6))
    _submit(algo, 2, _intent(role="exit"))
    algo.OnOrderEvent(_event(2, -100, fee=10))
    assert [f["fill_quantity"] for f in algo.fill_events] == [40, 60, -100]
    assert [f["order_event_id"] for f in algo.fill_events] == [2, 3, 2]
    assert algo.positions_by_lot == {}
    result = match_trades_fifo(algo.fill_events)
    assert result.violations == []
    assert sum(t["pnl_net"] for t in result.trades) == -20


def test_margin_calls_survive_export_and_order_126_detects_underflow():
    algo = _algo()
    _submit(algo, 1, _intent(3262))
    algo.OnOrderEvent(_event(1, 3262))
    algo.Transactions = SimpleNamespace(GetOrderById=lambda _: SimpleNamespace(Tag="Margin Call"))
    algo.OnOrderEvent(_event(124, -313, price=771.73, fee=1.565))
    algo.OnOrderEvent(_event(125, -283, price=704.07, fee=1.415))
    assert algo.positions_by_lot["L"].qty_open == 2666
    _submit(algo, 126, _intent(3262, role="exit"))
    algo.OnOrderEvent(_event(126, -3262, price=702.29, fee=16.31))
    assert [f["fill_quantity"] for f in algo.fill_events] == [3262, -313, -283, -3262]
    assert algo.fill_events[1]["order_tag"] == "Margin Call"
    result = match_trades_fifo(algo.fill_events)
    assert {v["fill"]["order_id"] for v in result.violations} == {124, 125, 126}
    assert any(v.get("remaining_unmatched_qty") == 596 for v in result.violations)


@pytest.mark.parametrize("early", [True, False])
def test_callback_order_preserves_submission_and_stop_even_after_gap(early):
    algo = _algo()
    event = _event(1, 100, price=15.73)

    def market_order(symbol, qty, asynchronous, tag):
        algo.Transactions = SimpleNamespace(GetOrderById=lambda _: SimpleNamespace(Tag=tag))
        if early:
            algo.OnOrderEvent(event)
        return SimpleNamespace(OrderId=1)

    algo.MarketOrder = market_order
    algo._submit_order_intent(_intent(), NOW)
    if not early:
        algo.OnOrderEvent(event)
    position = algo.positions_by_lot["L"]
    assert (position.initial_stop, position.trailing_ma_days) == (15.75, 23)
    fill = algo.fill_events[0]
    assert fill["submit_ts_utc"] == NOW.isoformat()
    assert fill["signal_ts_utc"] == (NOW - STEP).isoformat()
    assert fill["rule_version"] == "v2"
    assert fill["stop_price"] == 15.75
    assert algo.order_queue.pop_ready(NOW) == []
    protective_exit, = algo.order_queue.pop_ready(NOW + STEP)
    assert protective_exit.metadata["exit_reason"] == "entry_at_or_below_stop"
    assert protective_exit.qty == 100


@pytest.mark.parametrize("month,offset", [(1, 5), (7, 4)])
def test_partial_exit_uses_exchange_window_and_utc_queue_once(month, offset):
    algo = _algo()
    _submit(algo, 1, _intent())
    algo.OnOrderEvent(_event(1, 100))
    algo.positions_by_lot["L"].entry_day = date(2025, month, 14)
    now_local = datetime(2025, month, 18, 9, 30)
    now_utc = now_local.replace(tzinfo=UTC) + timedelta(hours=offset)
    for _ in range(2):
        algo._process_exit_rules(SimpleNamespace(Bars={"QBTS": SimpleNamespace(Low=16)}), now_local, now_utc)
    assert algo.pending_exit_qty_by_lot == {"L": 40}
    assert algo.order_queue.pop_ready(now_utc) == []
    intent, = algo.order_queue.pop_ready(now_utc + STEP)
    assert intent.signal_ts_utc == now_utc
    assert intent.qty == 40


def test_partial_exit_crosses_utc_day_boundary():
    algo = _algo()
    _submit(algo, 1, _intent())
    algo.OnOrderEvent(_event(1, 100))
    # The holding period now starts on the actual fill day, not the older intent date.
    algo.positions_by_lot["L"].entry_day = date(2025, 7, 14)
    position = algo._position_snapshot(algo.positions_by_lot["L"])
    intent = evaluate_partial_exit(
        position, datetime(2025, 7, 18, 19, 59), SimpleNamespace(partial_exit_time="any_bar"), bar_step_minutes=5,
    )
    assert intent.earliest_exec_ts_utc == datetime(2025, 7, 19, 0, 4, tzinfo=UTC)


@pytest.mark.parametrize(("day", "hour"), [(3, 12), (18, 15)])
def test_partial_close_window_respects_short_day_and_remaining_bar(day, hour):
    algo = _algo()
    _submit(algo, 1, _intent())
    algo.OnOrderEvent(_event(1, 100))
    algo.positions_by_lot["L"].entry_day = date(2025, 6, 25)
    algo.run_config.setups.common_breakout.partial_exit_time = "close_window"
    data = SimpleNamespace(Bars={"QBTS": SimpleNamespace(Low=16)})
    # Signal one step before the last executable pre-close bar, not for the auction.
    now = datetime(2025, 7, day, hour, 50)
    utc = now.replace(tzinfo=UTC) + timedelta(hours=4)
    algo._process_exit_rules(data, now - STEP, utc - STEP)
    assert len(algo.order_queue) == 0
    algo._process_exit_rules(data, now, utc)
    assert algo.order_queue.pop_ready(utc) == []
    intent, = algo.order_queue.pop_ready(utc + STEP)
    assert intent.qty == 40
    assert intent.signal_ts_utc == utc


def test_unidentified_buy_never_invents_a_stop():
    algo = _algo()
    algo.OnOrderEvent(_event(1, 10))
    assert algo.fill_events[0]["execution_issues"] == ["untracked_order"]
    assert next(iter(algo.positions_by_lot.values())).initial_stop == 0


def test_immediate_ticket_rejection_without_callback_releases_exit():
    algo = _algo()
    _submit(algo, 1, _intent())
    algo.OnOrderEvent(_event(1, 100))
    partial = _intent(40, role="exit", reason="partial_exit_day_3")
    assert algo._queue_exit_intent(partial)
    algo.MarketOrder = lambda *_: SimpleNamespace(OrderId=2, Status=7)
    algo._submit_order_intent(algo.order_queue.pop_ready(NOW)[0], NOW)
    assert not algo.pending_exit_qty_by_lot
    assert algo.runtime_debug["orders_rejected"] == 1
    assert algo._queue_exit_intent(partial)


def test_event_clock_wins_and_early_partial_callbacks_keep_order(tmp_path, monkeypatch):
    import importlib

    from backtester.engine.lean_ingest import load_lean_fills

    algo = _algo()
    algo.UtcTime = NOW + STEP

    def market_order(symbol, qty, asynchronous, tag):
        assert algo.order_intents[1]["stop_price"] == 15.75
        algo.OnOrderEvent(_event(9, 0, status=1, event=1, fee=0))
        algo.OnOrderEvent(_event(9, 40, status=2, fee=4))
        algo.OnOrderEvent(_event(9, 60, event=3, fee=6))
        return SimpleNamespace(OrderId=9)

    algo.MarketOrder = market_order
    algo._submit_order_intent(_intent(), NOW)
    assert algo.positions_by_lot["L"].qty_open == 100
    assert len(algo.order_events) == 3
    assert algo.fill_events[0]["fill_ts_utc"] == NOW.isoformat()
    algo.Portfolio = {"QBTS": SimpleNamespace(Quantity=100)}
    algo.daily_history = {}
    algo.setup_trace_events = []
    module = importlib.import_module("backtester.engine.algorithm.QM_MVP")
    monkeypatch.setattr(module, "Path", lambda _: tmp_path)
    algo.OnEndOfAlgorithm()
    exported = load_lean_fills(tmp_path)
    assert [f["order_event_id"] for f in exported] == [2, 3]
    assert [f["fill_quantity"] for f in exported] == [40, 60]
    assert json.loads((tmp_path / "lean_order_events_raw.json").read_text()) == algo.order_events
    debug = json.loads((tmp_path / "lean_runtime_debug.json").read_text())
    assert debug["local_positions_end"] == debug["lean_positions_end"] == {"QBTS": 100}


def test_cancel_after_partial_releases_only_unfilled_reservation_and_records_non_fills():
    algo = _algo()
    _submit(algo, 1, _intent())
    algo.OnOrderEvent(_event(1, 100))
    first = _intent(40, role="exit", reason="partial_exit_day_3")
    assert algo._queue_exit_intent(first)
    assert algo._queue_exit_intent(_intent(60, role="exit", reason="intraday_stop"))
    _submit(algo, 2, first)
    algo.OnOrderEvent(_event(2, -15, status=2))
    assert algo.pending_exit_qty_by_lot == {"L": 85}
    algo.OnOrderEvent(_event(2, 0, status=5, event=3, fee=0))
    assert algo.pending_exit_qty_by_lot == {"L": 60}
    assert algo.positions_by_lot["L"].qty_open == 85
    assert len(algo.fill_events) == 2
    assert len(algo.order_events) == 3


def test_invalid_entry_releases_reservation():
    algo = _algo()
    algo.submitted_lot_ids.add("L")
    _submit(algo, 1, _intent())
    algo.OnOrderEvent(_event(1, 0, status=7, fee=0))
    assert algo.submitted_lot_ids == set()
    assert not algo.fill_events
    assert algo.order_events[0]["order_status"] == "invalid"


@pytest.mark.parametrize(
    ("per_share", "minimum", "bps", "expected_fee", "expected_slip"),
    [(0.01, 2, 5, 2, 0.05), (0.03, 2, 5, 3, 0.05), (0.01, 4, 5, 4, 0.05), (0.01, 2, 9, 2, 0.09)],
)
def test_lean_cost_model_inputs_change_order_fee_and_fill_adjustment(
    monkeypatch, per_share, minimum, bps, expected_fee, expected_slip
):
    from backtester.engine.algorithm.execution import install_cost_models

    monkeypatch.setitem(
        sys.modules, "AlgorithmImports",
        SimpleNamespace(FeeModel=object, CashAmount=lambda value, currency: (value, currency), OrderFee=lambda x: x),
    )
    models = {}
    security = SimpleNamespace(
        SetFeeModel=lambda model: models.update(fee=model),
        SetSlippageModel=lambda model: models.update(slip=model),
        Price=100,
    )
    settings = SimpleNamespace(commission_per_share=per_share, min_commission=minimum, slippage_bps=bps)
    slips = {}
    install_cost_models(security, settings, slips)
    order = SimpleNamespace(Id=9, Quantity=-100)
    assert models["fee"].GetOrderFee(SimpleNamespace(Order=order)) == (expected_fee, "USD")
    assert models["slip"].GetSlippageApproximation(security, order) == pytest.approx(expected_slip)
    assert slips[9] == pytest.approx(expected_slip)
