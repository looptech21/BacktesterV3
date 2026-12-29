"""Setup decision ledger builder.

Builds deterministic artifacts that explain why setup candidates were taken or not taken.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any

from backtester.io_utils import read_json, write_json

SETUP_DECISIONS_FILE = "setup_decisions.json"
SETUP_DECISION_SUMMARY_FILE = "setup_decision_summary.json"
SCANNER_REJECTIONS_FILE = "scanner_rejections.json"
SCHEMA_VERSION = "1.2.0"

CANDIDATE_EVENT_TYPES = {"candidate_created", "entry_submitted", "entry_rejected", "entry_warning"}

_REASON_LABELS: dict[str, str] = {
    "ENTRY_BLOCKED_NO_MARGIN": "Blocked: Insufficient margin",
    "ENTRY_NOT_TRIGGERED": "Not triggered",
    "ENTRY_OPENING_WINDOW_INCOMPLETE": "Incomplete opening range",
    "ENTRY_ALREADY_USED": "Triggered but already held, reserved or bought today",
    "ENTRY_POSITION_LIMIT": "Triggered but position limit reached",
    "ENTRY_RISK_LIMIT": "Risk or concentration limit below one share",
    "EP_WINDOW_HISTORY_MISSING": "Incomplete opening volume history",
    "ENTRY_QTY_ZERO": "Rejected: Position size is zero",
    "ENTRY_SUBMITTED_UNFILLED": "Submitted but not filled",
    "EP_ADV20_MISSING": "Rejected: Missing ADV20 reference",
    "EP_GAP_UNDER_MIN": "Rejected: Gap below threshold",
    "EP_OPENING_VOLUME_RATIO_UNDER_MIN": "Rejected: Opening volume ratio below threshold",
    "EP_PRECOMPUTED_INCOMPLETE": "Rejected: Premarket precomputed row incomplete",
    "EP_PRECOMPUTED_MISSING": "Rejected: Premarket precomputed row missing",
    "EP_PRE_GAP_UNDER_MIN": "Rejected: Premarket gap below threshold",
    "EP_PRE_VOLUME_RATIO_UNDER_MIN": "Rejected: Premarket relative volume below threshold",
    "STOP_CAP_BREACH": "Rejected: Stop cap breach",
    "STOP_CAP_REFERENCE_MISSING": "Rejected: Stop cap reference missing",
    "STOP_DMINUS1_BAR_MISSING": "Rejected: Missing D-1 bar for stop",
    "STOP_DMINUS1_LOW_INVALID": "Rejected: Invalid D-1 low for stop",
    "STOP_DMINUS1_OPEN_INVALID": "Rejected: Invalid D-1 open for stop",
    "STOP_MODE_UNSUPPORTED": "Rejected: Unsupported stop mode",
    "STOP_NON_POSITIVE_RISK": "Rejected: Non-positive risk distance",
    "STOP_RUNNING_LOD_MISSING": "Rejected: Running low-of-day missing",
}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _norm_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _norm_day(value: Any) -> str:
    text = _norm_text(value)
    if len(text) >= 10:
        return text[:10]
    return text


def _parse_ts(value: Any) -> datetime | None:
    text = _norm_text(value)
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:
        return None


def _ts_text(value: Any) -> str:
    text = _norm_text(value)
    if text:
        return text
    return ""


def _reason_group(reason_code: str) -> str:
    code = _norm_text(reason_code).upper()
    if code.startswith("UNIVERSE_"):
        return "universe"
    if code.startswith("EP_"):
        return "ep_gate"
    if code.startswith("STOP_"):
        return "stop"
    if code == "ENTRY_BLOCKED_NO_MARGIN":
        return "margin"
    if code == "ENTRY_QTY_ZERO":
        return "risk_sizing"
    if code == "ENTRY_SUBMITTED_UNFILLED":
        return "execution"
    if code == "ENTRY_NOT_TRIGGERED":
        return "trigger"
    if code == "ENTRY_OPENING_WINDOW_INCOMPLETE":
        return "data_quality"
    if code:
        return "other"
    return ""


def _reason_label(reason_code: str) -> str:
    code = _norm_text(reason_code).upper()
    if not code:
        return ""
    if code in _REASON_LABELS:
        return _REASON_LABELS[code]
    return f"Unknown ({code})"


def _is_structured_setup_lot_id(
    lot_id: str,
    *,
    symbol: str,
    trade_day: str,
    setup_type: str,
    entry_stage: int,
) -> bool:
    lot = _norm_text(lot_id)
    if lot.count("|") < 3:
        return False
    parts = lot.split("|")
    if len(parts) < 4:
        return False
    if not parts[3].startswith("s"):
        return False
    if symbol and parts[0].upper() != symbol:
        return False
    if trade_day and parts[1] != trade_day:
        return False
    if setup_type and parts[2] != setup_type:
        return False
    if entry_stage > 0:
        try:
            parsed_stage = int(parts[3][1:])
        except Exception:
            return False
        if parsed_stage != entry_stage:
            return False
    return True


def _identity(row: dict[str, Any]) -> dict[str, Any] | None:
    symbol = _norm_text(row.get("symbol")).upper()
    setup_type = _norm_text(row.get("setup_type")).lower()
    trade_day = _norm_day(row.get("trade_day"))
    scan_day = _norm_day(row.get("scan_day"))
    entry_stage = _safe_int(row.get("entry_stage", 0), 0)

    if not symbol or not setup_type or not trade_day:
        return None

    fallback_key = f"{symbol}|{trade_day}|{setup_type}|s{entry_stage}"
    setup_lot_id = _norm_text(row.get("setup_lot_id"))
    structured = _is_structured_setup_lot_id(
        setup_lot_id,
        symbol=symbol,
        trade_day=trade_day,
        setup_type=setup_type,
        entry_stage=entry_stage,
    )
    candidate_key = setup_lot_id if structured else fallback_key

    return {
        "candidate_key": candidate_key,
        "fallback_key": fallback_key,
        "setup_lot_id": setup_lot_id if structured else "",
        "symbol": symbol,
        "setup_type": setup_type,
        "scan_day": scan_day,
        "trade_day": trade_day,
        "entry_stage": entry_stage,
    }


def _pick_latest(
    left_ts: str,
    right_ts: str,
) -> str:
    left_dt = _parse_ts(left_ts)
    right_dt = _parse_ts(right_ts)
    if left_dt is not None and right_dt is not None:
        return right_ts if right_dt >= left_dt else left_ts
    if right_dt is not None:
        return right_ts
    if left_dt is not None:
        return left_ts
    return right_ts if right_ts >= left_ts else left_ts


def _pick_earliest(
    left_ts: str,
    right_ts: str,
) -> str:
    left_dt = _parse_ts(left_ts)
    right_dt = _parse_ts(right_ts)
    if left_dt is not None and right_dt is not None:
        return right_ts if right_dt <= left_dt else left_ts
    if right_dt is not None:
        return right_ts
    if left_dt is not None:
        return left_ts
    return right_ts if right_ts <= left_ts else left_ts


def _get_or_create_candidate(
    *,
    candidates_by_key: dict[str, dict[str, Any]],
    candidates_by_fallback: dict[str, dict[str, Any]],
    identity: dict[str, Any],
) -> dict[str, Any]:
    candidate = candidates_by_key.get(identity["candidate_key"])
    fallback = candidates_by_fallback.get(identity["fallback_key"])
    if not candidate and fallback and (not fallback["setup_lot_id"] or not identity["setup_lot_id"]):
        candidate = fallback
    if candidate is None:
        candidate = {
            "candidate_key": identity["candidate_key"],
            "fallback_key": identity["fallback_key"],
            "setup_lot_id": identity["setup_lot_id"],
            "symbol": identity["symbol"],
            "setup_type": identity["setup_type"],
            "scan_day": identity["scan_day"],
            "trade_day": identity["trade_day"],
            "entry_stage": int(identity["entry_stage"]),
            "created_count": 0,
            "rejection_events": [],
            "submission_count": 0,
            "entry_fill_count": 0,
            "entry_order_ids": set(),
            "entry_fill_indices": [],
            "linked_trades": [],
            "first_event_ts_utc": "",
            "last_event_ts_utc": "",
        }
        candidates_by_key[candidate["candidate_key"]] = candidate
        candidates_by_fallback[candidate["fallback_key"]] = candidate
    else:
        if not candidate.get("setup_lot_id") and identity.get("setup_lot_id"):
            candidate["setup_lot_id"] = identity["setup_lot_id"]
        if not candidate.get("scan_day") and identity.get("scan_day"):
            candidate["scan_day"] = identity["scan_day"]

    return candidate


def _opening_issue(day: dict[str, Any], stage: int) -> dict[str, Any] | None:
    """Explain only missing intervals that overlap this candidate's opening range."""
    if not day or stage <= 0:
        return None
    opening = day.get("opening") or {}
    if str(stage) in opening and opening[str(stage)] is not False:
        return None

    session_open = time(9, 30)
    deadline = session_open.hour * 60 + session_open.minute + stage

    def overlaps(interval: str) -> bool:
        try:
            start, end = (time.fromisoformat(t) for t in interval.split("-"))
        except (AttributeError, ValueError):
            return False
        return start < end and end > session_open and start.hour * 60 + start.minute < deadline

    # The preflight only precomputes flags for common windows. Custom ladders
    # can use the explicit New York intervals from the same session.
    gaps = [g for g in (day.get("gaps") or []) if overlaps(g)]
    halts = [h for h in (day.get("halts") or []) if overlaps(h)]
    if not gaps and not halts and opening.get(str(stage)) is not False:
        return None
    return {"opening_minutes": stage, "gaps_ny": gaps, "halts_ny": halts}


def build_setup_decision_rows(
    setup_trace: list[dict[str, Any]],
    fills: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    *,
    preflight: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    coverage = {
        (symbol, day.get("date")): day
        for symbol, info in (preflight or {}).get("symbols", {}).items()
        for day in info.get("days", [])
        if day.get("phase") == "evaluation"
    }
    candidates_by_key: dict[str, dict[str, Any]] = {}
    candidates_by_fallback: dict[str, dict[str, Any]] = {}
    scanner_rejections: list[dict[str, Any]] = []

    for index, event in enumerate(setup_trace):
        if not isinstance(event, dict):
            continue
        event_type = _norm_text(event.get("event_type")).lower()
        event_ts = _ts_text(event.get("event_ts_utc"))

        if event_type == "scanner_rejected":
            reason_code = _norm_text(event.get("reason_code")).upper()
            scanner_rejections.append(
                {
                    "symbol": _norm_text(event.get("symbol")).upper(),
                    "scan_day": _norm_day(event.get("scan_day")),
                    "trade_day": _norm_day(event.get("trade_day")),
                    "reason_code": reason_code,
                    "reason_label": _reason_label(reason_code),
                    "reason_group": _reason_group(reason_code),
                    "message": _norm_text(event.get("message")),
                    "evidence": event.get("evidence") if isinstance(event.get("evidence"), dict) else {},
                    "event_ts_utc": event_ts,
                }
            )
            continue

        if event_type not in CANDIDATE_EVENT_TYPES:
            continue

        identity = _identity(event)
        if identity is None:
            continue

        candidate = _get_or_create_candidate(
            candidates_by_key=candidates_by_key,
            candidates_by_fallback=candidates_by_fallback,
            identity=identity,
        )

        if event_ts:
            if not candidate["first_event_ts_utc"]:
                candidate["first_event_ts_utc"] = event_ts
            else:
                candidate["first_event_ts_utc"] = _pick_earliest(candidate["first_event_ts_utc"], event_ts)
            if not candidate["last_event_ts_utc"]:
                candidate["last_event_ts_utc"] = event_ts
            else:
                candidate["last_event_ts_utc"] = _pick_latest(candidate["last_event_ts_utc"], event_ts)

        if event_type == "candidate_created":
            candidate["created_count"] = int(candidate.get("created_count", 0)) + 1
        if event_type not in {"entry_submitted", "entry_rejected"}:
            continue
        key = (_parse_ts(event_ts) or datetime.min.replace(tzinfo=UTC), _safe_int(event.get("event_seq"), index), index)
        if "last_action" not in candidate or key > candidate["last_action"][0]:
            candidate["last_action"] = (key, event)
        if event_type == "entry_submitted":
            candidate["submission_count"] = int(candidate.get("submission_count", 0)) + 1
        elif event_type == "entry_rejected":
            reason_code = _norm_text(event.get("reason_code")).upper()
            candidate["rejection_events"].append(
                {
                    "event_ts_utc": event_ts,
                    "reason_code": reason_code,
                    "message": _norm_text(event.get("message")),
                    "evidence": event.get("evidence") if isinstance(event.get("evidence"), dict) else {},
                }
            )

    by_order: dict[int, dict[str, Any]] = {}
    exit_indices: dict[tuple[int, int], list[int]] = {}
    for index, fill in enumerate(fills):
        if not isinstance(fill, dict):
            continue
        order_id = _safe_int(fill.get("order_id"))
        if _norm_text(fill.get("role")).lower() != "entry":
            event_id = _safe_int(fill.get("order_event_id"))
            exit_indices.setdefault((order_id, event_id), []).append(index)
            continue
        identity = _identity(fill)
        if identity is None:
            continue
        candidate = _get_or_create_candidate(
            candidates_by_key=candidates_by_key,
            candidates_by_fallback=candidates_by_fallback,
            identity=identity,
        )
        candidate["entry_fill_count"] = int(candidate.get("entry_fill_count", 0)) + 1
        candidate["entry_fill_indices"].append(index)
        if order_id:
            candidate["entry_order_ids"].add(order_id)
            by_order[order_id] = candidate
        fill_ts = _ts_text(fill.get("fill_ts_utc"))
        if fill_ts:
            if not candidate["first_event_ts_utc"]:
                candidate["first_event_ts_utc"] = fill_ts
            else:
                candidate["first_event_ts_utc"] = _pick_earliest(candidate["first_event_ts_utc"], fill_ts)
            if not candidate["last_event_ts_utc"]:
                candidate["last_event_ts_utc"] = fill_ts
            else:
                candidate["last_event_ts_utc"] = _pick_latest(candidate["last_event_ts_utc"], fill_ts)

    for trade in trades:
        if not isinstance(trade, dict):
            continue
        candidate = by_order.get(_safe_int(trade.get("entry_order_id")))
        if candidate is None and (identity := _identity(trade)):
            candidate = candidates_by_key.get(identity["candidate_key"]) or candidates_by_fallback.get(
                identity["fallback_key"]
            )
        if candidate:
            candidate["linked_trades"].append(trade)

    rows: list[dict[str, Any]] = []
    status_counts = {"taken": 0, "rejected": 0, "submitted_unfilled": 0, "not_triggered": 0}
    reason_counts: dict[str, int] = {}
    reason_counts_by_setup: dict[str, dict[str, int]] = {}

    for candidate in sorted(
        candidates_by_key.values(),
        key=lambda c: (
            str(c.get("trade_day", "")),
            str(c.get("symbol", "")),
            str(c.get("setup_type", "")),
            int(c.get("entry_stage", 0)),
        ),
    ):
        rejection_events = list(candidate.get("rejection_events", []))
        last_event = candidate.get("last_action", (None, {}))[1]

        entry_fill_count = int(candidate.get("entry_fill_count", 0))
        submission_count = int(candidate.get("submission_count", 0))
        rejection_count = len(rejection_events)

        if entry_fill_count > 0:
            status = "taken"
            reason_code = ""
            reason_message = ""
            evidence: dict[str, Any] = {}
        elif _norm_text(last_event.get("event_type")).lower() == "entry_rejected":
            status = "rejected"
            reason_code = _norm_text(last_event.get("reason_code")).upper()
            reason_message = _norm_text(last_event.get("message"))
            evidence = last_event["evidence"] if isinstance(last_event.get("evidence"), dict) else {}
        elif submission_count > 0:
            status = "submitted_unfilled"
            reason_code = "ENTRY_SUBMITTED_UNFILLED"
            reason_message = "Submitted but no entry fill was recorded"
            evidence = {"submission_count": submission_count}
        elif issue := _opening_issue(
            coverage.get((candidate["symbol"], candidate["trade_day"]), {}), candidate["entry_stage"]
        ):
            status = "incomplete_window"
            reason_code = "ENTRY_OPENING_WINDOW_INCOMPLETE"
            reason_message = f"Incomplete {issue['opening_minutes']}-minute opening range"
            if issue["gaps_ny"]:
                reason_message += ". Missing bars (New York) " + ", ".join(issue["gaps_ny"])
            if issue["halts_ny"]:
                reason_message += ". Trading halt (New York) " + ", ".join(issue["halts_ny"])
            evidence = issue
        else:
            status = "not_triggered"
            reason_code = "ENTRY_NOT_TRIGGERED"
            reason_message = "Candidate was created but never submitted"
            evidence = {}

        status_counts[status] = int(status_counts.get(status, 0)) + 1
        if reason_code:
            reason_counts[reason_code] = int(reason_counts.get(reason_code, 0)) + 1
            setup_type = str(candidate.get("setup_type", "unknown"))
            by_setup = reason_counts_by_setup.setdefault(setup_type, {})
            by_setup[reason_code] = int(by_setup.get(reason_code, 0)) + 1

        linked = candidate["linked_trades"]
        trade_ids = [_norm_text(t.get("trade_id")) for t in linked]
        exits = {(_safe_int(t.get("exit_order_id")), _safe_int(t.get("exit_order_event_id"))) for t in linked}
        pnl = (
            math.fsum(t["pnl_net"] for t in linked)
            if linked and all(isinstance(t.get("pnl_net"), (int, float)) for t in linked)
            else None
        )

        rows.append(
            {
                "candidate_key": str(candidate.get("candidate_key", "")),
                "setup_lot_id": str(candidate.get("setup_lot_id", "")),
                "symbol": str(candidate.get("symbol", "")),
                "setup_type": str(candidate.get("setup_type", "")),
                "scan_day": str(candidate.get("scan_day", "")),
                "trade_day": str(candidate.get("trade_day", "")),
                "entry_stage": int(candidate.get("entry_stage", 0) or 0),
                "status": status,
                "final_reason_code": reason_code,
                "final_reason_label": _reason_label(reason_code),
                "final_reason_group": _reason_group(reason_code),
                "final_reason_message": reason_message,
                "rejection_count": rejection_count,
                "rejection_events": rejection_events,
                "submission_count": submission_count,
                "entry_fill_count": entry_fill_count,
                "first_event_ts_utc": str(candidate.get("first_event_ts_utc", "")),
                "last_event_ts_utc": str(candidate.get("last_event_ts_utc", "")),
                "entry_order_ids": sorted(candidate["entry_order_ids"]),
                "exit_order_ids": sorted({order_id for order_id, _ in exits if order_id}),
                "entry_fill_indices": candidate["entry_fill_indices"],
                "exit_fill_indices": sorted(i for key in exits for i in exit_indices.get(key, [])),
                "linked_trade_ids": trade_ids,
                "linked_trade_id": trade_ids[0] if len(trade_ids) == 1 else "",
                "linked_trade_pnl_net": pnl,
                "evidence": evidence,
            }
        )

    scanner_rejection_counts: dict[str, int] = {}
    for row in scanner_rejections:
        code = _norm_text(row.get("reason_code")).upper()
        if not code:
            continue
        scanner_rejection_counts[code] = int(scanner_rejection_counts.get(code, 0)) + 1

    summary = {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "total_candidates": len(rows),
        "status_counts": status_counts,
        "reason_counts": dict(sorted(reason_counts.items())),
        "reason_counts_by_setup": {k: dict(sorted(v.items())) for k, v in sorted(reason_counts_by_setup.items())},
        "scanner_rejection_counts": dict(sorted(scanner_rejection_counts.items())),
    }

    scanner_rejections.sort(
        key=lambda r: (str(r.get("trade_day", "")), str(r.get("symbol", "")), str(r.get("reason_code", "")))
    )
    return rows, summary, scanner_rejections


def _build_setup_decision_artifacts(run_dir: Path) -> dict[str, Any]:
    run_path = Path(run_dir)
    setup_trace_path = run_path / "setup_trace.json"
    fills_path = run_path / "lean_fills_normalized.json"
    trades_path = run_path / "trades.json"

    setup_trace = read_json(setup_trace_path) if setup_trace_path.exists() else []
    fills = read_json(fills_path) if fills_path.exists() else []
    trades = read_json(trades_path) if trades_path.exists() else []

    if not isinstance(setup_trace, list):
        setup_trace = []
    if not isinstance(fills, list):
        fills = []
    if not isinstance(trades, list):
        trades = []

    quality_path = run_path / "data_quality.json"
    quality = read_json(quality_path) if quality_path.is_file() else {}
    setup_decisions, setup_decision_summary, scanner_rejections = build_setup_decision_rows(
        setup_trace, fills, trades, preflight=quality.get("preflight") if isinstance(quality, dict) else None
    )

    return {
        "setup_decisions": setup_decisions,
        "setup_decision_summary": setup_decision_summary,
        "scanner_rejections": scanner_rejections,
    }


def build_and_persist_setup_decision_artifacts(run_dir: Path) -> dict[str, Any]:
    artifacts = _build_setup_decision_artifacts(run_dir)
    write_json(run_dir / SETUP_DECISIONS_FILE, artifacts["setup_decisions"])
    write_json(run_dir / SETUP_DECISION_SUMMARY_FILE, artifacts["setup_decision_summary"])
    write_json(run_dir / SCANNER_REJECTIONS_FILE, artifacts["scanner_rejections"])
    return artifacts


def load_or_build_setup_decision_artifacts(run_dir: Path) -> dict[str, Any]:
    """Inspect a saved run. Recreate missing or legacy links in memory only."""
    run_path = Path(run_dir)
    decisions_path = run_path / SETUP_DECISIONS_FILE
    summary_path = run_path / SETUP_DECISION_SUMMARY_FILE
    scanner_path = run_path / SCANNER_REJECTIONS_FILE

    if decisions_path.exists() and summary_path.exists() and scanner_path.exists():
        try:
            decisions = read_json(decisions_path)
            summary = read_json(summary_path)
            scanner = read_json(scanner_path)
            if isinstance(decisions, list) and isinstance(summary, dict) and isinstance(scanner, list):
                if summary.get("schema_version") != SCHEMA_VERSION and all(
                    (run_path / name).exists()
                    for name in ("setup_trace.json", "lean_fills_normalized.json", "trades.json")
                ):
                    return _build_setup_decision_artifacts(run_path)
                return {
                    "setup_decisions": decisions,
                    "setup_decision_summary": summary,
                    "scanner_rejections": scanner,
                }
        except Exception:
            pass

    return _build_setup_decision_artifacts(run_path)
