import math
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from backtester.analysis import metrics
from backtester.analysis.setup_decisions import build_setup_decision_rows
from backtester.config import RunConfig
from backtester.io_utils import write_json


def test_us_sessions():
    from backtester.analysis.sessions import us_equity_sessions

    assert us_equity_sessions(date(2024, 3, 28), date(2024, 4, 1)) == (date(2024, 3, 28), date(2024, 4, 1))
    assert us_equity_sessions(date(2025, 1, 9), date(2025, 1, 9)) == ()
    assert us_equity_sessions(date(2021, 12, 31), date(2022, 1, 2)) == (date(2021, 12, 31),)


def _report(tmp_path, marks):
    values = []
    for ts, mark in marks:
        local = datetime.fromisoformat(ts).replace(tzinfo=ZoneInfo("America/New_York"))
        values.append([int(local.timestamp()), 100, 110, 80, mark])
    write_json(tmp_path / "QM_MVP.json", {"charts": {"Strategy Equity": {"series": {"Equity": {"values": values}}}}})


DAYS = ["2024-03-08", "2024-03-11", "2024-03-12", "2024-03-13"]
MARKS = [
    ("2024-03-08T00:00", 100),
    ("2024-03-08T15:30", 80),
    ("2024-03-09T00:00", 90),
    ("2024-03-12T00:00", 99),
    ("2024-03-13T00:00", 99),
    ("2024-03-13T20:00", 99),
]
SETUP = dict(symbol="AAPL", setup_type="common_breakout", trade_day=DAYS[0], entry_stage=1)
FILLS = [
    dict(SETUP, role="entry", qty=10, order_id=1, fill_ts_utc="2024-03-08T16:00:00Z"),
    dict(SETUP, role="exit", qty=4, order_id=2, fill_ts_utc="2024-03-08T17:00:00Z"),
    dict(SETUP, role="exit", qty=6, order_id=3, fill_ts_utc="2024-03-11T15:00:00Z"),
]
LOTS = [
    dict(SETUP, entry_order_id=1, exit_order_id=2, qty=4, trade_id="T1", pnl_net=-10),
    dict(SETUP, entry_order_id=1, exit_order_id=3, qty=6, trade_id="T2", pnl_net=9),
]


def _metrics(tmp_path, trades=LOTS, fills=FILLS, sessions=DAYS):
    config = RunConfig.model_validate(
        {
            "run_name": "test",
            "period": {"start_date": DAYS[0], "end_date": DAYS[-1]},
            "execution": {"initial_cash": 100.0},
            "data": {"parquet_root": tmp_path},
            "universe": {"tickers": ["AAPL"]},
        }
    )
    decisions, _, _ = build_setup_decision_rows([], fills, trades)
    return metrics.compute_run_metrics(
        trades,
        fills=fills,
        setup_decisions=decisions,
        run_dir=tmp_path,
        config=config,
        source_sessions=sessions,
    )


def test_open_holding_is_marked_over_dst_and_inactive_sessions(tmp_path):
    _report(tmp_path, MARKS)
    m = _metrics(tmp_path, LOTS[:1], FILLS[:2])
    assert m["portfolio_status"] == "complete"
    assert m["equity_dates"] == DAYS
    assert m["equity_curve"] == [90, 99, 99, 99]
    assert m["num_open_positions"] == 1
    assert m["net_pnl"] == -10
    assert m["portfolio_net_pnl"] == -1
    assert m["max_drawdown_pct"] == pytest.approx(0.1)
    assert m["sharpe"] == pytest.approx(0.0, abs=1e-12)  # -10%, +10%, 0, 0
    assert m["cagr"] == pytest.approx(0.99 ** (365.25 / 6) - 1)
    assert m["sessions_without_fills"] == 3
    assert m["annual_sessions"] == 252 and m["risk_free_rate"] == 0


def test_nonzero_sample_sharpe(tmp_path):
    _report(tmp_path, MARKS[:-1] + [("2024-03-13T20:00", 108.9)])
    m = _metrics(tmp_path, [], FILLS[:1])
    # -10%, +10%, 0, +10%
    assert m["sharpe"] == pytest.approx(math.sqrt(252) * 0.025 / math.sqrt(0.0275 / 3))


@pytest.mark.parametrize("missing", ["report", "valuation", "source", "bad_value", "mismatch"])
def test_incomplete_equity_excluded(tmp_path, missing):
    marks = list(MARKS)
    if missing == "valuation":
        del marks[3]
    if missing == "bad_value":
        marks[3] = (marks[3][0], float("nan"))
    if missing == "mismatch":
        marks[-1] = (marks[-1][0], 110)
    if missing != "report":
        _report(tmp_path, marks)
    m = _metrics(tmp_path, sessions=DAYS[1:] if missing == "source" else DAYS)
    assert m["portfolio_status"] == "incomplete"
    assert m["portfolio_reasons"]
    if missing in {"report", "valuation", "bad_value"}:
        assert m["sharpe"] is None and m["cagr"] is None


def test_technical_split_does_not_affect_position_or_portfolio(tmp_path):
    _report(tmp_path, MARKS)
    m = _metrics(tmp_path)
    assert (m["num_fills"], m["num_closed_lots"], m["num_exit_orders"]) == (3, 2, 2)
    assert (m["num_closed_positions"], m["num_setups_taken"]) == (1, 1)
    assert m["win_rate"] == 0 and m["profit_factor"] == 0
    split = [
        dict(t, trade_id=t["trade_id"] + n, qty=t["qty"] // 2, pnl_net=t["pnl_net"] / 2)
        for t in LOTS
        for n in ("a", "b")
    ]
    other = _metrics(tmp_path, split)
    assert other["num_closed_lots"] == 4
    for key in ("sharpe", "cagr", "max_drawdown_pct", "equity_curve", "win_rate", "profit_factor", "net_pnl"):
        assert other[key] == m[key]
    rows, _, _ = build_setup_decision_rows([], FILLS, split)
    assert rows[0]["linked_trade_ids"] == ["T1a", "T1b", "T2a", "T2b"]
    assert rows[0]["linked_trade_pnl_net"] == -1
    assert rows[0]["entry_order_ids"] == [1]
    assert rows[0]["exit_order_ids"] == [2, 3]


def test_no_losses_has_no_finite_profit_factor(tmp_path):
    _report(tmp_path, MARKS[:-1] + [("2024-03-13T20:00", 110)])
    m = _metrics(tmp_path, [dict(LOTS[0], pnl_net=1), LOTS[1]])
    assert m["profit_factor"] is None
    assert m["profit_factor_status"] == "no_losses"


def test_capital_and_costs_are_derived_from_executions(tmp_path):
    _report(tmp_path, [(ts, 100 if n == 0 else 86 if n < 3 else 80) for n, (ts, _) in enumerate(MARKS)])
    fills = [dict(f, fill_price=5, fee=f["qty"], slippage=0.01) for f in FILLS]
    lots = [dict(t, pnl_gross=0, pnl_net=-2 * t["qty"]) for t in LOTS]
    m = _metrics(tmp_path, lots, fills)
    assert m["fees"] == 20 and m["slippage"] == pytest.approx(0.03)
    assert m["gross_pnl"] == 0 and m["net_pnl"] == m["portfolio_net_pnl"] == -20
    assert m["turnover"] == 1.0
    assert m["exposure"] == pytest.approx(30 / 86 / 4)
    assert m["num_partial_exits"] == 1
    assert m["small_sample"] is True


def test_comparison_excludes_unfit_and_links_chart_to_rank(tmp_path):
    from backtester.analysis.comparison import compare_runs
    from backtester.gui.pages.compare_page import _build_equity_chart, _build_rows
    from backtester.gui.state import RunSummary

    def run(i, status="ok", **overrides):
        _report(tmp_path, MARKS[:-1] + [("2024-03-13T20:00", 100 + i)])
        values = _metrics(tmp_path, [LOTS[0], dict(LOTS[1], pnl_net=10 + i)])
        values.update(
            quality_status="verified",
            quality_reasons=[],
            comparison_evidence={
                "source_sha256": "a" * 64,
                "data_sha256": "b" * 64,
                "tickers": ["AAPL"],
                "image": "quantconnect/lean@sha256:" + "c" * 64,
            },
        )
        values.update(overrides)
        return RunSummary(i, "same_name", "exp", status, "", f"2024-04-{30 - i:02}", metrics=values)

    runs = [run(i) for i in range(1, 8)]
    runs.extend(
        [
            run(8, status="skipped"),
            run(9, status="error"),
            run(10, quality_status="no_trades"),
            run(11, quality_status="restricted"),
            run(12, quality_status="invalid"),
            run(13, num_fills=0),
            run(14, equity_curve=[]),
            run(15, portfolio_status="incomplete"),
            run(16, equity_curve=[1, 2, float("nan"), 3]),
            run(17, period_end="2024-03-12"),
            run(18, risk_free_rate=0.02),
            run(19, num_closed_lots=0),
            RunSummary(20, "legacy", "e", "ok", "", "", metrics={"sharpe": 100}),
        ]
    )
    comparison = compare_runs(runs)
    rows = _build_rows(comparison)
    assert [r["id"] for r in rows if r["rank"]] == [7, 6, 5, 4, 3, 2, 1]
    assert all(r["reason"] for r in rows[7:])
    assert all("score" not in r for r in rows)
    fig = _build_equity_chart(comparison)
    assert [t.meta for t in fig.data] == [r["id"] for r in rows[:5]]
    assert list(fig.data[0].x) == DAYS
    assert list(fig.data[0].y) == [90, 99, 99, 107]
    assert compare_runs(runs[:7], metric="max_drawdown_pct").ranked[0].id == 1

    split = run(21)
    split.metrics = dict(runs[0].metrics, num_trades=999, num_closed_lots=999)
    assert [r.id for r in compare_runs([split, runs[0]]).ranked] == [1, 21]
    different = run(22)
    different.metrics["comparison_basis"]["universe"] = ["MSFT"]
    assert not compare_runs([different]).ranked
    different.metrics["comparison_evidence"]["tickers"] = ["MSFT"]
    mixed = compare_runs([runs[0], different])
    assert not mixed.ranked
    assert len(mixed.groups) == 2
    assert len(compare_runs([runs[0], different], group=next(iter(mixed.groups))).ranked) == 1

    for key in ("source_sha256", "data_sha256", "tickers", "image"):
        incomplete = run(23)
        incomplete.metrics["comparison_evidence"].pop(key)
        assert not compare_runs([incomplete]).ranked
    assert not compare_runs([run(24, comparison_evidence=None), run(25, comparison_evidence=None)]).ranked


def test_results_reload_fills_and_open_lots_without_modification(tmp_path):
    from nicegui import ui

    from backtester.gui.pages.compare_page import render_compare_page
    from backtester.gui.pages.results_page import _execution_tables, _prepare_setup_decision_rows
    from backtester.gui.services.backtest_service import BacktestService
    from backtester.gui.state import init_app_state

    service = BacktestService(init_app_state(tmp_path))
    run_dir = tmp_path / "sample"
    lots = [{"entry_order_id": 1, "remaining_qty": 6, "remaining_entry_fee": 3}]
    write_json(run_dir / "lean_fills_normalized.json", FILLS[:2])
    write_json(run_dir / "open_lots.json", lots)
    write_json(run_dir / "trades.json", LOTS[:1])
    before = {p.name: p.read_bytes() for p in run_dir.iterdir()}
    artifacts = service.load_run_artifacts(run_dir)
    assert artifacts["fills"] == FILLS[:2]
    assert artifacts["open_lots"] == lots
    assert {p.name: p.read_bytes() for p in run_dir.iterdir()} == before
    rows, _, _ = build_setup_decision_rows([], FILLS, LOTS)
    assert _prepare_setup_decision_rows(rows)[0]["linked_trade_id"] == "T1, T2"
    with ui.column() as page:
        render_compare_page(service)
        _execution_tables(artifacts)
    assert {"Executions (2)", "Open lots (1)"} <= {e.props["label"] for e in page if isinstance(e, ui.expansion)}
    page.delete()


def test_final_session_before_weekend_has_valuation_and_open_pnl(tmp_path):
    _report(tmp_path, [("2025-07-18T00:00", 100), ("2025-07-18T20:00", 103)])
    config = RunConfig.model_validate(
        {
            "period": {"start_date": "2025-07-18", "end_date": "2025-07-20"},
            "execution": {"initial_cash": 100},
            "data": {"parquet_root": tmp_path},
            "universe": {"tickers": ["AAPL"]},
        }
    )
    fills = [dict(FILLS[0], fill_ts_utc="2025-07-18T14:01:00Z", qty=1, fill_price=20)]
    result = metrics.compute_run_metrics(
        [], fills=fills, run_dir=tmp_path, config=config, source_sessions=["2025-07-18"]
    )
    assert result["portfolio_status"] == "complete"
    assert result["equity_dates"] == ["2025-07-18"]
    assert result["unrealized_net_pnl"] == 3


def test_entry_windows_count_separately_from_setups(tmp_path):
    _report(tmp_path, MARKS)
    config = RunConfig.model_validate(
        {
            "period": {"start_date": DAYS[0], "end_date": DAYS[-1]},
            "execution": {"initial_cash": 100},
            "data": {"parquet_root": tmp_path},
            "universe": {"tickers": ["AAPL"]},
        }
    )
    windows = [dict(SETUP, entry_stage=n, status="taken" if n == 1 else "not_triggered") for n in (1, 5, 60)]
    result = metrics.compute_run_metrics(
        LOTS, fills=FILLS, run_dir=tmp_path, config=config, source_sessions=DAYS, setup_decisions=windows
    )
    assert (result["num_setups"], result["num_setups_taken"], result["num_entry_windows"]) == (1, 1, 3)
