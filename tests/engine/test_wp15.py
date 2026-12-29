"""Alpha 2 regressions. All prices, splits and orders are synthetic."""

import hashlib
import json
import shutil
import zipfile
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from backtester.analysis.market_data import history_dates
from backtester.analysis.minute_audit import regular_minutes
from backtester.analysis.setup_decisions import build_setup_decision_rows
from backtester.config import RunConfig
from backtester.engine.algorithm.QM_MVP import QM_MVP
from backtester.engine.data_converter import convert_parquet_to_lean
from backtester.engine.market_check import check_market_data, check_scenarios, conversion_config
from backtester.paths import is_frozen_dataset_path
from tests.engine.test_historical_selection import frozen_case
from tests.engine.test_market_check import bars, config, write
from tests.engine.test_wp14 import CTX, DATES, adapter


def price_case(tmp_path, end, *, split=False):
    cfg = frozen_case(tmp_path, 40)
    root = cfg.data.parquet_root
    index = regular_minutes(history_dates(cfg.period.start_date, 21)[0], end)[::5]
    if split:
        archive = cfg.data.split_events_file
        archive.write_text("symbol,report_date,split_factor\nNVDA,2018-10-25,5:1\nNVDA,2018-10-26,3:1\n")
        manifest = root.parent.parent / "manifests/build_manifest.json"
        meta = json.loads(manifest.read_bytes())
        meta["split_events_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(meta))
    value = 5 / 15 if split else 199.32 / 40
    pd.DataFrame(
        dict(
            symbol="NVDA",
            ts_utc=index,
            open=value,
            close=value,
            high=value * 1.06,
            low=value * 0.94,
            volume=75000 if split else 4000,
        )
    ).to_parquet(root / "symbol=NVDA/year=2018.parquet", index=False)
    d = cfg.model_dump()
    d["setups"]["common_breakout"]["breakout_level_mode"] = "high_20"
    d["data"]["quality_mode"] = "acceptance"
    return d


def test_moved_build_and_conflicting_provenance(tmp_path):
    d = price_case(tmp_path, date(2018, 10, 24))
    source = d["data"]["parquet_root"]
    moved = tmp_path / "relocated"
    shutil.copytree(source.parent.parent, moved)
    for idx, path in enumerate((source, moved / "bars/5m")):
        assert is_frozen_dataset_path(path) and is_frozen_dataset_path(path.parent)
        d["data"].update(parquet_root=path, lean_data_root=tmp_path / f"run_{idx}")
        cfg = RunConfig.model_validate(d)
        pre = check_market_data(cfg)
        assert pre["status"] == "ready"
        assert pre["history"]["NVDA"][-1]["close"] == 199.32
        convert_parquet_to_lean(conversion_config(cfg, ["NVDA"]))
        with zipfile.ZipFile(next(cfg.data.lean_data_root.rglob("*.zip"))) as z:
            row = z.read(z.namelist()[0]).splitlines()[0].split(b",")
            assert (row[4], row[5]) == (b"1993200", b"100")
    (moved / "manifests/selected_minutes.json").write_text("{}")
    assert check_market_data(cfg)["status"] == "blocked"
    with pytest.raises(ValueError, match="Conflicting"):
        convert_parquet_to_lean(conversion_config(cfg, ["NVDA"]))
    d["data"]["split_adjustment_mode"] = "splits_backward"
    with pytest.raises(ValueError):
        RunConfig.model_validate(d)


def test_historical_floor_before_rounding_in_warmup_and_during_execution(tmp_path):
    d = price_case(tmp_path, date(2018, 10, 26), split=True)
    for end in (24, 25, 26):
        d["period"]["end_date"] = date(2018, 10, end)
        c = RunConfig.model_validate(d)
        pre = check_market_data(c)
        assert pre["status"] == "ready"
        symbol = pre["symbols"]["NVDA"]
        algo = QM_MVP()
        algo.run_config = c
        algo.unit_changes = {"NVDA": symbol["splits"]}
        history = pd.DataFrame(pre["history"]["NVDA"])
        assert symbol["nominal_closes"]["2018-10-24"] == 5
        for day in (23, 24):
            if day == 24:
                history.loc[len(history)] = dict(
                    history.iloc[-1], trading_day="2018-10-24", nominal_close=symbol["nominal_closes"]["2018-10-24"]
                )
            ok, reason, evidence = algo._evaluate_universe_filters(
                ticker="NVDA",
                day=date(2018, 10, day),
                signal_day=date(2018, 10, day + 1),
                hist=history,
                close_value=history.close.iloc[-1],
            )
            assert (ok, reason, evidence["close"]) == (True, None, 5)
    assert history.close.iloc[-1] == 0.3333


@pytest.mark.parametrize("scale", [1, 10])
def test_equal_ranges_not_tighter(scale):
    df = pd.DataFrame(
        dict(
            ticker="ABC",
            trading_day=DATES,
            high=[6.5] * 113 + [10.30] + [10.28] * 4 + [10.20] * 5,
            low=[5.5] * 113 + [10.20] * 5 + [10.10] * 5,
            close=[6] * 113 + [10.20] * 5 + [10.16] * 5,
            volume=[1000000] * 113 + [500000] * 10,
        )
    )
    df[["high", "low", "close"]] *= scale
    df["open"] = df.close
    df.volume = df.volume / scale
    for profile in ("legacy", "wp9", "only_tightening"):
        assert not adapter(profile, "opening" if profile == "legacy" else "high_20").compute_setups(df, CTX)


@pytest.mark.parametrize("strategy", ["common_breakout", "episodic_pivot"])
def test_reentry_never_borrows_preflight(tmp_path, strategy):
    raw = config(tmp_path, mode="acceptance", start="2025-07-17", end="2025-07-18").model_dump()
    raw["data"]["parquet_root"] = tmp_path / "bars/15m"
    for key in ("common_breakout", "episodic_pivot"):
        raw["setups"][key].update(enabled=key == strategy, entry_ladder_minutes=[15])
    raw["setups"]["episodic_pivot"]["opening_volume_window_minutes"] = 15
    cases = []
    for retry in (False, True):
        raw["setups"][strategy]["reentry_after_stop"] = retry
        cases.append((str(retry), {}, RunConfig.model_validate(raw)))
    c = cases[0][2]
    write(c, bars(c, prior=103).iloc[::15])
    for group in (cases, cases[::-1]):
        result = {n: r["status"] for names, r in check_scenarios(group) for n in names}
        assert result == {"False": "ready", "True": "blocked"}


def test_pivot_missing_session_cannot_be_replaced_with_older_one():
    algo = QM_MVP()
    algo._bar_step_minutes = 5
    days = history_dates(date(2025, 6, 3), 21)
    intent = SimpleNamespace(
        metadata=dict(
            opening_volume_window_minutes=10,
            opening_volume_basis="same_window",
            min_opening_volume_ratio=1,
            min_gap_pct=10,
        )
    )
    for missing in ("volume", "day"):
        df = pd.DataFrame(dict(trading_day=days, opening_volume=100.0, close=10.0))
        df.loc[df.trading_day == date(2025, 5, 21), "opening_volume"] = float("nan")
        algo.daily_history = {"A": df.dropna() if missing == "day" else df}
        algo.opening_context_by_ticker = {}
        for m in (35, 40):
            result = algo._evaluate_ep_activation_proxy(
                ticker="A", intent=intent, now_est=datetime(2025, 6, 3, 9, m), bar=SimpleNamespace(Volume=50, Open=11)
            )
        assert result["code"] == "EP_WINDOW_HISTORY_MISSING"
        assert result["evidence"]["missing_sessions"] == ["2025-05-21"]


def test_journal_orders_transient_rejection_and_terminal_status():
    base = dict(
        symbol="ABC",
        setup_type="common_breakout",
        scan_day="2024-01-02",
        trade_day="2024-01-03",
        entry_stage=5,
        setup_lot_id="ABC|2024-01-03|common_breakout|s5",
    )
    events = [
        dict(base, event_type="candidate_created", event_ts_utc="2024-01-03T14:30:00Z"),
        dict(
            base, event_type="entry_rejected", event_ts_utc="2024-01-03T14:40:00Z", reason_code="ENTRY_POSITION_LIMIT"
        ),
        dict(base, event_type="entry_submitted", event_ts_utc="2024-01-03T14:45:00Z", event_seq=3),
    ]
    for ordered in (events, events[::-1]):
        row = build_setup_decision_rows(ordered, [], [])[0][0]
        assert row["status"] == "submitted_unfilled"
        assert row["rejection_events"][0]["reason_code"] == "ENTRY_POSITION_LIMIT"
    terminal = dict(events[-1], event_type="entry_rejected", event_seq=4, reason_code="ENTRY_ORDER_CANCELED")
    row = build_setup_decision_rows([terminal, *events], [], [])[0][0]
    assert row["status"] == "rejected" and row["final_reason_code"] == "ENTRY_ORDER_CANCELED"
