from __future__ import annotations

from pathlib import Path

from backtester.analysis.setup_decisions import (
    SCANNER_REJECTIONS_FILE,
    SETUP_DECISIONS_FILE,
    SETUP_DECISION_SUMMARY_FILE,
    build_and_persist_setup_decision_artifacts,
    build_setup_decision_rows,
    load_or_build_setup_decision_artifacts,
)
from backtester.io_utils import write_json


def test_build_setup_decision_rows_statuses_reason_and_fallback_linking() -> None:
    setup_trace = [
        {
            "event_type": "candidate_created",
            "event_ts_utc": "2024-01-02T14:30:00+00:00",
            "symbol": "TSLA",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-02",
            "trade_day": "2024-01-02",
            "entry_stage": 1,
            "setup_lot_id": "TSLA|2024-01-02|common_breakout|s1",
        },
        {
            "event_type": "entry_rejected",
            "event_ts_utc": "2024-01-02T14:35:00+00:00",
            "symbol": "TSLA",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-02",
            "trade_day": "2024-01-02",
            "entry_stage": 1,
            "setup_lot_id": "TSLA|2024-01-02|common_breakout|s1",
            "reason_code": "STOP_MODE_UNSUPPORTED",
            "message": "Unsupported stop mode",
        },
        {
            "event_type": "entry_rejected",
            "event_ts_utc": "2024-01-02T14:36:00+00:00",
            "symbol": "TSLA",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-02",
            "trade_day": "2024-01-02",
            "entry_stage": 1,
            "setup_lot_id": "TSLA|2024-01-02|common_breakout|s1",
            "reason_code": "ENTRY_QTY_ZERO",
            "message": "qty=0",
        },
        {
            "event_type": "candidate_created",
            "event_ts_utc": "2024-01-03T14:30:00+00:00",
            "symbol": "AAPL",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-03",
            "trade_day": "2024-01-03",
            "entry_stage": 1,
            "setup_lot_id": "AAPL|2024-01-03|common_breakout|s1",
        },
        {
            "event_type": "entry_submitted",
            "event_ts_utc": "2024-01-03T14:31:00+00:00",
            "symbol": "AAPL",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-03",
            "trade_day": "2024-01-03",
            "entry_stage": 1,
            "setup_lot_id": "AAPL|2024-01-03|common_breakout|s1",
        },
        {
            "event_type": "candidate_created",
            "event_ts_utc": "2024-01-04T14:30:00+00:00",
            "symbol": "NVDA",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-04",
            "trade_day": "2024-01-04",
            "entry_stage": 1,
            "setup_lot_id": "NVDA|2024-01-04|common_breakout|s1",
        },
        {
            "event_type": "entry_submitted",
            "event_ts_utc": "2024-01-04T14:31:00+00:00",
            "symbol": "NVDA",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-04",
            "trade_day": "2024-01-04",
            "entry_stage": 1,
            "setup_lot_id": "NVDA|2024-01-04|common_breakout|s1",
        },
        {
            "event_type": "candidate_created",
            "event_ts_utc": "2024-01-05T14:30:00+00:00",
            "symbol": "MSFT",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-05",
            "trade_day": "2024-01-05",
            "entry_stage": 1,
            "setup_lot_id": "MSFT|2024-01-05|common_breakout|s1",
        },
        {
            "event_type": "candidate_created",
            "event_ts_utc": "2024-01-08T14:30:00+00:00",
            "symbol": "GOOG",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-08",
            "trade_day": "2024-01-08",
            "entry_stage": 1,
            "setup_lot_id": "GOOG|2024-01-08|common_breakout|s1",
        },
        {
            "event_type": "entry_rejected",
            "event_ts_utc": "2024-01-08T14:31:00+00:00",
            "symbol": "GOOG",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-08",
            "trade_day": "2024-01-08",
            "entry_stage": 1,
            "setup_lot_id": "GOOG|2024-01-08|common_breakout|s1",
            "reason_code": "EP_GAP_UNDER_MIN",
            "message": "gap below min",
        },
        {
            "event_type": "entry_submitted",
            "event_ts_utc": "2024-01-08T14:32:00+00:00",
            "symbol": "GOOG",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-08",
            "trade_day": "2024-01-08",
            "entry_stage": 1,
            "setup_lot_id": "GOOG|2024-01-08|common_breakout|s1",
        },
        {
            "event_type": "scanner_rejected",
            "event_ts_utc": "2024-01-02T13:00:00+00:00",
            "symbol": "TSLA",
            "scan_day": "2024-01-02",
            "trade_day": "2024-01-02",
            "reason_code": "UNIVERSE_ADV20_UNDER_MIN",
            "message": "adv20 below threshold",
            "evidence": {"adv20": 12345.0},
        },
    ]

    fills = [
        {
            "role": "entry",
            "symbol": "AAPL",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-03",
            "trade_day": "2024-01-03",
            "entry_stage": 1,
            "setup_lot_id": "AAPL|2024-01-03|common_breakout|s1",
            "fill_ts_utc": "2024-01-03T14:32:00+00:00",
        },
        {
            "role": "entry",
            "symbol": "GOOG",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-08",
            "trade_day": "2024-01-08",
            "entry_stage": 1,
            "setup_lot_id": "GOOG",
            "fill_ts_utc": "2024-01-08T14:33:00+00:00",
        },
    ]

    trades = [
        {
            "trade_id": "T0001",
            "symbol": "AAPL",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-03",
            "trade_day": "2024-01-03",
            "entry_stage": 1,
            "setup_lot_id": "AAPL|2024-01-03|common_breakout|s1",
            "pnl_net": 100.0,
        },
        {
            "trade_id": "T0002",
            "symbol": "GOOG",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-08",
            "trade_day": "2024-01-08",
            "entry_stage": 1,
            "setup_lot_id": "GOOG",
            "pnl_net": 50.0,
        },
    ]

    rows, summary, scanner = build_setup_decision_rows(setup_trace, fills, trades)

    assert len(rows) == 5
    assert summary["total_candidates"] == 5
    assert summary["status_counts"] == {
        "taken": 2,
        "rejected": 1,
        "submitted_unfilled": 1,
        "not_triggered": 1,
    }

    by_symbol = {str(r["symbol"]): r for r in rows}
    assert by_symbol["TSLA"]["status"] == "rejected"
    assert by_symbol["TSLA"]["final_reason_code"] == "ENTRY_QTY_ZERO"
    assert by_symbol["TSLA"]["final_reason_group"] == "risk_sizing"

    assert by_symbol["AAPL"]["status"] == "taken"
    assert by_symbol["AAPL"]["linked_trade_id"] == "T0001"

    assert by_symbol["NVDA"]["status"] == "submitted_unfilled"
    assert by_symbol["MSFT"]["status"] == "not_triggered"

    # GOOG fill/trade have malformed setup_lot_id, linked through fallback key
    assert by_symbol["GOOG"]["status"] == "taken"
    assert by_symbol["GOOG"]["linked_trade_id"] == "T0002"

    assert len(scanner) == 1
    assert scanner[0]["reason_group"] == "universe"


def test_build_and_load_setup_decision_artifacts_round_trip(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir(parents=True, exist_ok=True)

    setup_trace = [
        {
            "event_type": "candidate_created",
            "event_ts_utc": "2024-01-02T14:30:00+00:00",
            "symbol": "TSLA",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-02",
            "trade_day": "2024-01-02",
            "entry_stage": 1,
            "setup_lot_id": "TSLA|2024-01-02|common_breakout|s1",
        },
        {
            "event_type": "entry_rejected",
            "event_ts_utc": "2024-01-02T14:31:00+00:00",
            "symbol": "TSLA",
            "setup_type": "common_breakout",
            "scan_day": "2024-01-02",
            "trade_day": "2024-01-02",
            "entry_stage": 1,
            "setup_lot_id": "TSLA|2024-01-02|common_breakout|s1",
            "reason_code": "ENTRY_QTY_ZERO",
            "message": "qty=0",
        },
    ]

    write_json(run_dir / "setup_trace.json", setup_trace)
    write_json(run_dir / "lean_fills_normalized.json", [])
    write_json(run_dir / "trades.json", [])

    generated = build_and_persist_setup_decision_artifacts(run_dir)
    assert (run_dir / SETUP_DECISIONS_FILE).exists()
    assert (run_dir / SETUP_DECISION_SUMMARY_FILE).exists()
    assert (run_dir / SCANNER_REJECTIONS_FILE).exists()
    assert generated["setup_decision_summary"]["total_candidates"] == 1

    loaded = load_or_build_setup_decision_artifacts(run_dir)
    assert loaded["setup_decision_summary"]["total_candidates"] == 1
    assert loaded["setup_decisions"][0]["status"] == "rejected"
