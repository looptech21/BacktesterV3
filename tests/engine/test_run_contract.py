"""Failure modes identified in the 2026-12-12 audit. No market data required."""

import json

import pytest
from pydantic import ValidationError

from backtester.config import RunConfig, SweepConfig
from backtester.engine.runner import _stage_match, _stage_parse
from backtester.experiment import experiment_id
from backtester.sweep.grid import expand_sweep


def config(**changes):
    return RunConfig.model_validate(
        {
            "data": {"parquet_root": "sample/bars/1m"},
            "universe": {"tickers": ["EXAMPLE"]},
            "period": {"start_date": "2025-07-15", "end_date": "2025-07-16"},
            **changes,
        }
    )


@pytest.mark.parametrize("content", [None, "{", "{}", "[1]", "[{}]", '[{"qty":5,"fill_price":0}]'])
def test_missing_or_invalid_fills_fail_parse(tmp_path, content):
    if content is not None:
        (tmp_path / "lean_fills_raw.json").write_text(content)
    stage, fills = _stage_parse(tmp_path)
    assert stage.status == "error" and stage.error
    assert fills == []


def test_valid_empty_list_is_distinct(tmp_path):
    (tmp_path / "lean_fills_raw.json").write_text("[]")
    stage, fills = _stage_parse(tmp_path)
    assert stage.status == "ok" and not fills


def test_sale_without_inventory_fails_match():
    stage, matched = _stage_match([{"role": "exit", "symbol": "TSLA", "side": "SELL", "qty": 2, "fill_price": 5}])
    assert matched.violations
    assert stage.status == "error"


@pytest.mark.parametrize(
    "key,value",
    [("slipage_bps", 5), ("min_commission", -1), ("slippage_bps", 10000), ("commission_per_share", float("nan"))],
)
def test_bad_costs_fail_validation(key, value):
    with pytest.raises(ValidationError):
        config(execution={key: value})


def test_typo_in_sweep_cannot_create_identical_experiments():
    sweep = SweepConfig(base_config="test", grid={"values": {"execution.slipage_bps": [1, 9]}})
    with pytest.raises(ValueError):
        expand_sweep(sweep, config())


def test_execution_fingerprint_changes_independently_of_experiment(tmp_path):
    from backtester.experiment import execution_evidence

    a = config()
    b = config(runner={"docker_image": "different"})
    assert experiment_id(a) == experiment_id(b)

    def fingerprint(image, inputs):
        return execution_evidence(tmp_path, a, ["EXAMPLE"], image, inputs)["execution_id"]

    assert len({fingerprint("a", {}), fingerprint("b", {}), fingerprint("a", {"hash": "new"})}) == 3


def test_missing_forced_sales_are_detected(tmp_path):
    from backtester.engine.lean_ingest import reconcile_lean_events

    events = [
        {
            "orderId": i,
            "orderEventId": 2,
            "status": "filled",
            "time": 1588268760,
            "fillQuantity": q,
            "symbolValue": "TSLA",
            "fillPrice": 771.73,
        }
        for i, q in [(124, -313), (125, -283), (126, -3262)]
    ]
    (tmp_path / "QM_MVP-order-events.json").write_text(json.dumps(events))
    issues = reconcile_lean_events(tmp_path, [], max_error_rate=0.01)
    assert any("124" in issue for issue in issues) and any("125" in issue for issue in issues)


@pytest.mark.parametrize(
    "key,values",
    [
        ("setups.common_breakout.orh_window_minutes", [5, 30]),
        ("setups.episodic_pivot.entry_ladder_minutes", [[1], [1, 1]]),
        ("setups.episodic_pivot.max_stop_multiple_hard", [2, 3]),
        ("setups.common_breakout.stop_mode", ["running_lod", "running_lod_at_entry"]),
        ("data.timestamp_alignment", ["utc", "eastern"]),
        ("execution.slippage_bps", []),
    ],
)
def test_ineffective_variants_fail_before_dispatch(key, values):
    with pytest.raises(ValueError):
        expand_sweep(SweepConfig(base_config="example", grid={"values": {key: values}}), config())


def test_journal_cannot_silently_drop_rejections(tmp_path):
    from backtester.engine.lean_ingest import reconcile_order_journals

    for file in ("lean_order_events_raw.json", "lean_order_intents.json"):
        (tmp_path / file).write_text("[]")
    (tmp_path / "QM_MVP-order-events.json").write_text(
        json.dumps([{"orderId": 1, "orderEventId": 1, "status": "invalid"}])
    )
    errors = reconcile_order_journals(tmp_path, [])
    assert any("Missing order events" in e for e in errors)
    (tmp_path / "lean_order_events_raw.json").write_text("{}")
    with pytest.raises(ValueError):
        reconcile_order_journals(tmp_path, [])
