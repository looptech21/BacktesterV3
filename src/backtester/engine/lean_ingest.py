"""Parse LEAN output JSON into normalized fill records.

Ported from BacktesterV2/reporting/lean_ingest.py.
"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from math import isfinite
from pathlib import Path
from typing import Any


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise ValueError(f"{path.name}: expected a JSON array of objects")
    return data


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _normalize_fill(raw: dict[str, Any]) -> dict[str, Any]:
    times = ["fill_ts_utc"]
    if "untracked_order" not in raw.get("execution_issues", []):
        times.extend(["signal_ts_utc", "submit_ts_utc"])
    for key in ("symbol", "side", "role", *times):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise ValueError(f"Missing {key} in LEAN fill")
    for key in ("qty", "order_id", "fill_price", "fee"):
        if type(raw.get(key)) not in (int, float) or not isfinite(raw[key]):
            raise ValueError(f"Invalid {key} in LEAN fill")
    if (
        raw["qty"] <= 0
        or int(raw["qty"]) != raw["qty"]
        or raw["order_id"] <= 0
        or int(raw["order_id"]) != raw["order_id"]
        or raw["fill_price"] <= 0
        or raw["fee"] < 0
    ):
        raise ValueError("Invalid quantity, ID, price or fee")
    if (raw["role"], raw["side"]) not in {("entry", "BUY"), ("exit", "SELL")}:
        raise ValueError("Unsupported direction or role")
    signed = raw["qty"] if raw["side"] == "BUY" else -raw["qty"]
    if raw.get("fill_quantity", signed) != signed:
        raise ValueError("Inconsistent signed fill quantity")
    for key in times:
        if datetime.fromisoformat(raw[key]).tzinfo is None:
            raise ValueError(f"{key} must include timezone")
    raw_qty = _safe_int(raw.get("qty", raw.get("fill_quantity", 0)))
    side = str(raw.get("side", "")).upper()
    if not side:
        side = "SELL" if raw_qty < 0 else "BUY"
    role = str(raw.get("role", "")).lower()
    if role not in {"entry", "exit"}:
        role = "entry" if side == "BUY" else "exit"

    normalized_qty = abs(raw_qty) if raw_qty != 0 else abs(_safe_int(raw.get("fill_quantity", 0)))
    if normalized_qty == 0:
        normalized_qty = abs(_safe_int(raw.get("entry_qty", 0)))

    return {
        **raw,
        "fill_quantity": signed,
        "experiment_id": str(raw.get("experiment_id", "")),
        "order_id": _safe_int(raw.get("order_id", 0)),
        "symbol": str(raw.get("symbol", "")).upper(),
        "side": side,
        "role": role,
        "setup_type": str(raw.get("setup_type", "unknown")),
        "setup_lot_id": str(raw.get("setup_lot_id", "")),
        "entry_stage": _safe_int(raw.get("entry_stage", 0)),
        "stop_mode": str(raw.get("stop_mode", "")),
        "scan_day": str(raw.get("scan_day", "")),
        "trade_day": str(raw.get("trade_day", "")),
        "order_type": str(raw.get("order_type", "MARKET")),
        "signal_ts_utc": str(raw.get("signal_ts_utc", raw.get("entry_signal_ts_utc", ""))),
        "submit_ts_utc": str(raw.get("submit_ts_utc", raw.get("signal_ts_utc", ""))),
        "fill_ts_utc": str(raw.get("fill_ts_utc", raw.get("entry_fill_ts_utc", ""))),
        "qty": normalized_qty,
        "fill_price": _safe_float(raw.get("fill_price", raw.get("entry_price", 0.0))),
        "fee": _safe_float(raw.get("fee", 0.0)),
        "slippage": _safe_float(raw.get("slippage", 0.0)),
        "exit_reason": str(raw.get("exit_reason", "")),
        "leakage_guard": str(raw.get("leakage_guard", "strict_t_plus_1")),
        "rule_version": str(raw.get("rule_version", "")),
        "metadata": dict(raw.get("metadata", {})) if isinstance(raw.get("metadata"), dict) else {},
    }


def _sort_key_fill(item: dict[str, Any]) -> tuple[str, int, str]:
    return (
        str(item.get("fill_ts_utc", "")),
        _safe_int(item.get("order_id", 0)),
        str(item.get("symbol", "")),
    )


def load_lean_trades(run_dir: Path) -> list[dict[str, Any]]:
    return _load_json_list(run_dir / "lean_trades_raw.json")


def load_lean_fills(run_dir: Path) -> list[dict[str, Any]]:
    raw_fills = _load_json_list(run_dir / "lean_fills_raw.json")
    normalized = [_normalize_fill(item) for item in raw_fills]
    return sorted(normalized, key=_sort_key_fill)


def reconcile_order_journals(run_dir: Path, fills: list[dict[str, Any]]) -> list[str]:
    """Require every LEAN event, including orders that never filled."""
    journal = _load_json_list(run_dir / "lean_order_events_raw.json")
    intents = _load_json_list(run_dir / "lean_order_intents.json")
    path = run_dir / "QM_MVP-order-events.json"
    native = _load_json_list(path) if path.exists() else []
    expected = {(item["orderId"], item["orderEventId"]): item for item in native}
    issues = []
    if len(expected) != len(native):
        issues.append("Duplicate native order event")
    for seq, item in enumerate(journal, 1):
        key = (item["order_id"], item["order_event_id"])
        event = expected.pop(key, None)
        if (
            not event
            or item["event_seq"] != seq
            or item["symbol"] != event["symbolValue"]
            or item["order_status"] != event["status"].lower()
            or datetime.fromisoformat(item["event_ts_utc"]).timestamp() != event["time"]
            or item["fill_quantity"] != event["fillQuantity"]
            or abs(item["fill_price"] - event["fillPrice"]) > 1e-10
            or abs((item["fee"] or 0) - event.get("orderFeeAmount", 0)) > 1e-10
        ):
            issues.append(f"Unreconciled order event {key}")
    if expected:
        issues.append(f"Missing order events: {list(expected)[:5]}")
    by_order = {intent["order_id"]: intent for intent in intents}
    if len(by_order) != len(intents) or set(by_order) != {e["orderId"] for e in native}:
        issues.append("Intent and native order IDs differ")
    for fill in fills:
        intent = by_order.get(fill["order_id"])
        if not intent or any(
            intent.get(key) != fill.get(key)
            for key in ("intent_id", "symbol", "setup_lot_id", "role", "side", "order_tag")
        ):
            issues.append(f"Unreconciled intent for {fill['order_id']}")
        elif datetime.fromisoformat(intent["earliest_exec_ts_utc"]) > datetime.fromisoformat(
            fill["submit_ts_utc"]
        ) or datetime.fromisoformat(intent["signal_ts_utc"]) != datetime.fromisoformat(fill["signal_ts_utc"]):
            issues.append(f"Invalid intent timing for {fill['order_id']}")
    return issues


def reconcile_lean_events(run_dir: Path, fills: list[dict[str, Any]], *, max_error_rate: float) -> list[str]:
    """Compare exports against the independent LEAN order-event file, including forced sales."""
    path = run_dir / "QM_MVP-order-events.json"
    if not path.exists() and not fills:
        # LEAN omits the file when there are no orders. Confirm this from the native result.
        summary = json.loads((run_dir / "QM_MVP-summary.json").read_text(encoding="utf-8"))
        if int(summary["statistics"]["Total Orders"]) == 0:
            return []
    events = _load_json_list(path)
    errors = []
    orders = {int(e["orderId"]) for e in events}
    invalid = {int(e["orderId"]) for e in events if e["status"] == "invalid"}
    if orders and len(invalid) / len(orders) > max_error_rate:
        errors.append(f"Rejected orders exceed limit: {len(invalid)}/{len(orders)}")
    submitted = {int(e["orderId"]): e["time"] for e in events if e["status"] == "submitted"}
    by_id = {}
    for fill in fills:
        key = (fill["order_id"], fill["order_event_id"])
        if key in by_id:
            errors.append(f"Duplicate exported fill {key}")
        by_id[key] = fill
    for event in events:
        if not event["fillQuantity"]:
            continue
        key = (event["orderId"], event["orderEventId"])
        fill = by_id.pop(key, None)
        if fill is None:
            errors.append(f"Missing LEAN fill {key}")
            continue
        for native, local in [
            ("fillPrice", "fill_price"),
            ("fillQuantity", "fill_quantity"),
            ("orderFeeAmount", "fee"),
        ]:
            # LEAN serializes binary floats (e.g. 280 * .005 as 1.4000000000000001).
            tolerance = Decimal(0) if native == "fillQuantity" else Decimal("1e-10")
            if abs(Decimal(str(event.get(native, 0))) - Decimal(str(fill[local]))) > tolerance:
                errors.append(f"{key} {local} differs from LEAN")
        if event["symbolValue"] != fill["symbol"]:
            errors.append(f"{key} symbol differs from LEAN")
        if "untracked_order" in fill.get("execution_issues", []):
            errors.append(f"{key} untracked order")
            continue
        signal, submit, executed = [
            datetime.fromisoformat(fill[k]).timestamp() for k in ("signal_ts_utc", "submit_ts_utc", "fill_ts_utc")
        ]
        if submit != submitted.get(key[0]) or executed != event["time"]:
            errors.append(f"{key} timestamps differ from LEAN")
        if not signal < submit <= executed:
            errors.append(f"{key} invalid signal, submission or fill sequence")
    errors.extend(f"Unconfirmed export {key}" for key in by_id)
    return errors
