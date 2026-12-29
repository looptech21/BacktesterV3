"""An incomplete opening range is not evidence of a failed breakout."""

from pathlib import Path

import pytest

from backtester.analysis.setup_decisions import (
    build_and_persist_setup_decision_artifacts,
    build_setup_decision_rows,
    load_or_build_setup_decision_artifacts,
)
from backtester.gui.pages.results_page import filter_setup_decision_rows
from backtester.io_utils import write_json


def candidate(stage=60, symbol="NVDA", setup="common_breakout"):
    return dict(
        event_type="candidate_created",
        event_ts_utc="2025-03-28T20:00:00Z",
        symbol=symbol,
        setup_type=setup,
        scan_day="2025-03-28",
        trade_day="2025-03-31",
        entry_stage=stage,
        setup_lot_id=f"{symbol}|2025-03-31|{setup}|s{stage}",
    )


def preflight(**updates):
    day = dict(
        date="2025-03-31",
        phase="evaluation",
        opening={"1": True, "5": True, "60": False},
        gaps=["09:35-09:40", "14:31-14:32"],
        halts=[],
    )
    return {"symbols": {"NVDA": {"days": [day | updates]}}}


@pytest.mark.parametrize("setup", ["common_breakout", "episodic_pivot"])
def test_incomplete_opening_is_scoped_by_symbol_session_and_window(setup):
    events = [candidate(stage, setup=setup) for stage in (1, 5, 15, 60)] + [candidate(symbol="MSFT", setup=setup)]
    rows, summary, _ = build_setup_decision_rows(events, [], [], preflight=preflight())
    assert summary["status_counts"]["incomplete_window"] == 2
    assert summary["status_counts"]["not_triggered"] == 3
    assert summary["reason_counts"]["ENTRY_OPENING_WINDOW_INCOMPLETE"] == 2
    selected = filter_setup_decision_rows(rows, status="incomplete_window", reason_group="data_quality")
    assert [(r["symbol"], r["entry_stage"]) for r in selected] == [("NVDA", 15), ("NVDA", 60)]
    assert all(r["rejection_count"] == 0 and r["evidence"]["gaps_ny"] == ["09:35-09:40"] for r in selected)
    assert all("09:35-09:40" in r["final_reason_message"] for r in selected)
    for history in [
        None,
        preflight(date="2025-03-28"),
        preflight(phase="warmup"),
        preflight(opening={}, gaps=["10:30-10:31"]),
    ]:
        assert build_setup_decision_rows(events, [], [], preflight=history)[1]["status_counts"]["not_triggered"] == 5


def test_coverage_cannot_replace_explicit_actions():
    base = candidate()
    history = preflight(gaps=[], halts=["09:40-09:50"])

    def result(extra=(), fills=()):
        return build_setup_decision_rows([base, *extra], list(fills), [], preflight=history)[0][0]

    assert result()["evidence"]["halts_ny"] == ["09:40-09:50"]
    submitted = dict(base, event_type="entry_submitted")
    rejected = dict(base, event_type="entry_rejected", reason_code="ENTRY_POSITION_LIMIT")
    assert result([submitted])["status"] == "submitted_unfilled"
    assert result([rejected])["final_reason_code"] == "ENTRY_POSITION_LIMIT"
    assert result([rejected], [dict(base, role="entry", order_id=1)])["status"] == "taken"


def test_historical_window_is_rebuilt_only_in_memory(tmp_path: Path):
    for name, rows in [("setup_trace", [candidate()]), ("lean_fills_normalized", []), ("trades", [])]:
        write_json(tmp_path / f"{name}.json", rows)
    write_json(tmp_path / "data_quality.json", {"preflight": preflight()})
    write_json(tmp_path / "setup_decision_summary.json", {"schema_version": "1.1.0"})
    write_json(tmp_path / "setup_decisions.json", [{"status": "not_triggered"}])
    write_json(tmp_path / "scanner_rejections.json", [])
    original = {p: p.read_bytes() for p in tmp_path.iterdir()}
    report = load_or_build_setup_decision_artifacts(tmp_path)
    assert report["setup_decisions"][0]["status"] == "incomplete_window"
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == original
    saved = build_and_persist_setup_decision_artifacts(tmp_path)
    assert saved["setup_decisions"] == report["setup_decisions"]
    assert load_or_build_setup_decision_artifacts(tmp_path) == saved
