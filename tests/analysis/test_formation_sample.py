import zipfile
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest

from scripts import prepare_formation_sample as sample
from scripts.validate_formation_sample import CONTROLS, check_pair, settings, verify_marks, verify_orders


def test_common_grid_excludes_conflicts_gaps_and_splits(monkeypatch):
    symbols = ["ABC", "DEF", "GHI", "JKL", "MNO", "PQR"]
    monkeypatch.setattr(sample, "SYMBOLS", symbols)
    start = date(2025, 7, 3)
    grid = pd.date_range("2025-07-03 13:30", periods=2, freq="min", tz="UTC")

    def row(symbol, minute, price=1):
        return dict(symbol=symbol, ts_utc=grid[minute], is_rth=True, open=1, high=2, low=1, close=price, volume=10)

    data = pd.DataFrame(
        [
            row("ABC", 0),
            row("ABC", 0),
            row("ABC", 1, 2),
            row("DEF", 0),
            row("DEF", 1),
            row("DEF", 1, 2),
            row("GHI", 0),
            row("GHI", 1) | {"is_rth": False},
            row("JKL", 0),
            row("JKL", 1),
            row("MNO", 0),
            row("MNO", 1, 3),
        ]
    )
    assert sample.coverage(data, grid, {"JKL": [SimpleNamespace(ex_date=start)]}, start) == {
        "ABC": "complete",
        "DEF": "conflict",
        "GHI": "incomplete",
        "JKL": "split",
        "MNO": "invalid",
        "PQR": "absent",
    }


def test_comparison_changes_only_the_selected_parameter(tmp_path):
    def config(mode):
        result = settings(["ABC"], date(2025, 7, 3), date(2025, 7, 7), tmp_path / "5m", mode).model_dump()
        result.pop("run_name")
        return result

    base = config("opening")
    breakout = base["setups"]["common_breakout"]
    assert breakout["entry_ladder_minutes"] == [5]
    breakout["breakout_level_mode"] = "high_20"
    assert config("high_20") == base
    for mode, changes in CONTROLS.items():
        alternate = config("high_20")
        alternate["setups"]["common_breakout"].update(changes)
        assert alternate != base and alternate == config(mode)


@pytest.mark.parametrize("bar_count", [210, 42])
def test_marks_require_actual_early_close_and_include_costs(tmp_path, bar_count):
    folder = tmp_path / "lean_data/equity/usa/minute/abc"
    folder.mkdir(parents=True)
    fills = [
        dict(symbol="ABC", fill_ts_utc="2025-07-03T14:00:00+00:00", fill_quantity=2, fill_price=10, fee=1),
        dict(symbol="ABC", fill_ts_utc="2025-07-07T14:00:00+00:00", fill_quantity=-2, fill_price=11, fee=1),
    ]
    metrics = dict(starting_balance=100, equity_dates=["2025-07-03", "2025-07-07"], equity_curve=[103, 100])

    def write_feed(count):
        step = 210 // bar_count
        with zipfile.ZipFile(folder / "20250703_trade.zip", "w") as archive:
            rows = [f"{(570 + step * i - 1) * 60000},1,1,1,120000,100" for i in range(1, count + 1)]
            archive.writestr("bars.csv", "\n".join(rows))

    write_feed(bar_count)
    verify_marks(tmp_path, fills, metrics)
    with pytest.raises(ValueError, match="portfolio mark"):
        verify_marks(tmp_path, fills, metrics | {"equity_curve": [104, 100]})
    write_feed(bar_count - 1)
    with pytest.raises(ValueError, match="Closing bar"):
        verify_marks(tmp_path, fills, metrics)


def test_management_requires_same_history_even_when_input_files_match():
    evidence = dict(revision="git", source_sha256="hash", image="image", tickers=["ABC"], data_sha256="short")
    control = dict(sources={"abc.parquet": "digest"}, evidence=evidence)
    other = control | {"evidence": evidence | {"data_sha256": "long"}}
    check_pair({"opening": other, "high_20": control}, "high_20")
    with pytest.raises(ValueError, match="same warm-up"):
        check_pair({"protect": other, "high_20": control}, "protect")
    with pytest.raises(ValueError, match="Matched source"):
        check_pair({"opening": other, "high_20": control | {"sources": {}}}, "high_20")


def test_orders_require_delayed_fill_and_matching_journal():
    signal = "2024-11-07T14:42:00+00:00"
    fill = "2024-11-07T14:43:00+00:00"
    check = {"symbols": {"ABC": {"last_bar_utc": fill}}}
    common = dict(
        order_id=1,
        intent_id=1,
        symbol="ABC",
        setup_lot_id="ABC",
        role="entry",
        signal_ts_utc=signal,
        submit_ts_utc=fill,
    )
    order = common | dict(terminal_status="filled", earliest_exec_ts_utc=fill)
    submitted = dict(order_id=1, order_status="submitted", event_seq=1)
    event = common | dict(
        order_status="filled", event_seq=2, fill_price=90, fee=1, fill_quantity=3, event_ts_utc=fill, fill_ts_utc=fill
    )
    verify_orders([event], [order], [submitted, event], check)
    with pytest.raises(ValueError, match="Unmatched"):
        verify_orders([event], [order], [submitted, event | {"fee": 2}], check)
    with pytest.raises(ValueError, match="Unmatched"):
        verify_orders([event | {"signal_ts_utc": fill}], [order | {"signal_ts_utc": fill}], [submitted, event], check)
