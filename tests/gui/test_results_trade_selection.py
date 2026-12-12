from __future__ import annotations

from backtester.gui.pages.results_page import (
    filter_scanner_rejection_rows,
    filter_setup_decision_rows,
    get_trade_by_row_id,
    pick_selected_trade_id,
    trade_row_id,
)


def test_pick_selected_trade_id_prefers_previous_selection_when_present():
    trades = [
        {"trade_id": "T0001", "symbol": "AAPL"},
        {"trade_id": "T0002", "symbol": "TSLA"},
    ]

    assert pick_selected_trade_id(trades, "T0002") == "T0002"
    assert pick_selected_trade_id(trades, "MISSING") == "T0001"
    assert pick_selected_trade_id([], "T0002") is None


def test_get_trade_by_row_id_handles_explicit_and_generated_ids():
    trades = [
        {"trade_id": "T0001", "symbol": "AAPL"},
        {"trade_id": "", "symbol": "TSLA"},
    ]

    assert trade_row_id(trades[0], 0) == "T0001"
    assert trade_row_id(trades[1], 1) == "trade_1"
    assert get_trade_by_row_id(trades, "T0001") == trades[0]
    assert get_trade_by_row_id(trades, "trade_1") == trades[1]
    assert get_trade_by_row_id(trades, "nope") is None



def test_filter_setup_decision_rows_applies_all_dimensions():
    rows = [
        {
            "symbol": "TSLA",
            "setup_type": "common_breakout",
            "status": "rejected",
            "final_reason_group": "ep_gate",
            "trade_day": "2024-01-02",
            "year": "2024",
        },
        {
            "symbol": "AAPL",
            "setup_type": "episodic_pivot",
            "status": "taken",
            "final_reason_group": "",
            "trade_day": "2024-02-01",
            "year": "2024",
        },
    ]

    filtered = filter_setup_decision_rows(
        rows,
        symbol="TSLA",
        setup_type="common_breakout",
        status="rejected",
        reason_group="ep_gate",
        year="2024",
    )
    assert len(filtered) == 1
    assert filtered[0]["symbol"] == "TSLA"



def test_filter_scanner_rejection_rows_filters_symbol_reason_group_and_year():
    rows = [
        {"symbol": "TSLA", "reason_group": "universe", "trade_day": "2024-01-02", "year": "2024"},
        {"symbol": "AAPL", "reason_group": "universe", "trade_day": "2023-12-01", "year": "2023"},
    ]

    filtered = filter_scanner_rejection_rows(rows, symbol="TSLA", reason_group="universe", year="2024")
    assert len(filtered) == 1
    assert filtered[0]["symbol"] == "TSLA"



def test_filter_setup_decision_rows_all_defaults_do_not_filter_out_rows():
    rows = [
        {"symbol": "TSLA", "setup_type": "common_breakout", "status": "rejected", "final_reason_group": "ep_gate", "year": "2024"},
        {"symbol": "AAPL", "setup_type": "episodic_pivot", "status": "taken", "final_reason_group": "", "year": "2025"},
    ]
    filtered = filter_setup_decision_rows(rows)
    assert len(filtered) == 2



def test_filter_scanner_rejection_rows_all_defaults_do_not_filter_out_rows():
    rows = [
        {"symbol": "TSLA", "reason_group": "universe", "year": "2024"},
        {"symbol": "AAPL", "reason_group": "ep_gate", "year": "2025"},
    ]
    filtered = filter_scanner_rejection_rows(rows)
    assert len(filtered) == 2
