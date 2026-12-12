import csv
import io
from copy import deepcopy

from nicegui import Client, ui

from backtester.gui.components import trade_inspection
from backtester.gui.components.trade_journal import TradeJournal, filter_lots, journal_csv, journal_rows
from backtester.gui.pages.results_page import _prepare_setup_decision_rows


def lots():
    base = {
        "symbol": "QBTS",
        "setup_type": "common_breakout",
        "entry_order_id": 7,
        "entry_signal_ts_utc": "2025-05-09T13:34:00+00:00",
        "entry_fill_ts_utc": "2025-05-09T13:35:00+00:00",
        "entry_fee": 0.605,
        "exit_fee": 1,
        "slippage": 1.33,
        "qty": 121,
    }
    return [
        dict(base, trade_id="T01", exit_reason="partial_exit_day_1", pnl_net=186.4474525),
        dict(base, trade_id="T02", exit_reason="stop", pnl_net=-12.50),
        {"trade_id": "T03", "symbol": "AAPL", "pnl_net": 0, "entry_fill_ts_utc": "2025-01-03T14:35:00Z"},
    ]


def test_filtering_keeps_order_and_raw_values_even_for_shared_entry_orders():
    trades = lots()
    original = deepcopy(trades)
    rows = journal_rows(trades)
    assert rows[0]["entry"] == "2025-05-09 09:35:00"
    assert rows[2]["entry"] == "2025-01-03 09:35:00"
    assert rows[0]["net"] == trades[0]["pnl_net"]
    assert filter_lots(rows, {}, {"T01", "T02"}) == rows[:2]
    filters = {"symbol": "QBTS", "setup": "Common Breakout", "outcome": "Loss", "exit_reason": "Stop"}
    assert filter_lots(rows, filters, {"T01", "T02"}) == [rows[1]]
    assert filter_lots(rows, {"outcome": "Flat"}) == [rows[2]]
    assert filter_lots(rows, {"symbol": "AAPL"}, {"T01", "T02"}) == []
    assert trades == original


def test_missing_prices_and_ambiguous_timestamps_do_not_turn_into_zero_or_local_times():
    rows = journal_rows([{}, {"pnl_net": float("nan"), "entry_fill_ts_utc": "2025-01-03T14:35:00"}])
    for row in rows:
        assert row["entry"] == "—" and row["net"] is None and row["outcome"] == "Unknown"
    assert rows[0]["trade_id"] != rows[1]["trade_id"]


def test_csv_includes_all_matching_lots_without_rounding_or_formula_interpretation():
    trades = lots()
    trades[0]["exit_reason"] = "  =2+3"
    out = journal_csv(trades, filter_lots(journal_rows(trades), {"symbol": "QBTS"}))
    rows = list(csv.DictReader(io.StringIO(out.decode("utf-8-sig"))))
    assert [r["trade_id"] for r in rows] == ["T01", "T02"]
    assert rows[0]["entry_fill_ts_utc"] == trades[0]["entry_fill_ts_utc"]
    assert rows[0]["pnl_net"] == "186.4474525"
    assert rows[1]["pnl_net"] == "-12.5"
    assert rows[0]["exit_reason"].startswith("'")


def test_selection_details_and_export_follow_filter_and_clear_on_no_matches():
    trades = lots()
    selected = []
    with Client.auto_index_client, ui.column() as container:
        journal = TradeJournal(5, trades, selected.append)
        assert selected[-1] is trades[0]
        assert "173.95 USD" in journal.summary.text
        assert "Fees  1.605 USD" in [e.text for e in journal.detail.descendants() if isinstance(e, ui.label)]
        journal.select(1)
        assert selected[-1] is trades[1]
        journal.table.pagination = {"page": 3, "rowsPerPage": 10, "sortBy": "net", "descending": True}
        journal.reset({"T01", "T02"})
        assert journal.table.pagination == {"page": 1, "rowsPerPage": 10, "sortBy": None, "descending": False}
        journal.filters["symbol"].value = "AAPL"
        journal.refresh()
        assert selected[-1] is None and not journal.detail.visible
        assert not journal.table.selected and not journal.export.enabled
        journal.reset()
        assert selected[-1] is trades[0] and journal.export.enabled
        assert journal.table.pagination["page"] == 1 and len(journal.table.rows) == 3
        container.clear()


def test_setup_links_keep_partial_exits_and_historical_single_ids():
    rows = _prepare_setup_decision_rows(
        [{"linked_trade_ids": ["T01", "T02"]}, {"linked_trade_id": "T03"}, {"linked_trade_ids": "T04"}, {}]
    )
    assert [row["linked_trade_ids"] for row in rows] == [["T01", "T02"], ["T03"], ["T04"], []]
    assert rows[0]["linked_trade_id"] == "T01, T02"


def test_chart_context_follows_run_instead_of_reusing_the_last_feed(monkeypatch, tmp_path):
    default = tmp_path / "default" / "bars"
    alternate = tmp_path / "other" / "bars"
    for root in (default, alternate):
        for timeframe in ("1m", "5m", "1d"):
            folder = root / timeframe / "symbol=QBTS"
            folder.mkdir(parents=True)
            (folder / "year=2025.parquet").touch()
    monkeypatch.setattr(trade_inspection, "DATASET_PARQUET_BASE", default)
    monkeypatch.setattr(ui, "run_javascript", lambda _: None)
    with Client.auto_index_client, ui.column() as container:
        panel = trade_inspection.TradeInspectionPanel()
        panel.set_context({"data": {"parquet_root": str(default / "5m")}})
        assert panel.market_data.parquet_base == default
        assert panel._execution_timeframe == "5m"
        panel.set_context({"data": {"parquet_root": str(alternate / "1m")}})
        assert panel.market_data.parquet_base == alternate
        assert panel._daily_timeframe == "1d" and panel._execution_timeframe == "1m"
        panel.set_context({"data": {"parquet_root": str(tmp_path / "missing" / "bars" / "1m")}})
        assert panel._source_select.value is None
        panel.set_active_trade(lots()[0])
        assert panel.root.visible and "unavailable" in panel._status_label.text
        panel.set_active_trade(None)
        assert not panel.root.visible
        historical = tmp_path / "parquet" / "session=rth" / "timeframe=1m"
        historical.mkdir(parents=True)
        (historical / "ohlcv_2024-05.parquet").touch()
        panel.set_context({"data": {"parquet_root": str(historical)}})
        assert panel.market_data.parquet_base == tmp_path / "parquet"
        assert panel._session == "rth" and panel._execution_timeframe == "1m"
        container.clear()
