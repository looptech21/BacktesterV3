"""WP18a. Archive an explicit StockScanner snapshot without rewriting past observations."""

import argparse
import hashlib
import json
import math
import re
from datetime import UTC, date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from backtester.analysis.sessions import us_equity_sessions
from backtester.engine.historical import listing_at
from backtester.paths import is_frozen_dataset_path

if __package__:
    from .reconstruct_listings import events
else:
    from reconstruct_listings import events

NY = ZoneInfo("America/New_York")
SIGNAL_FIELDS = (
    "entity_type",
    "entity_id",
    "signal_type",
    "horizon",
    "score",
    "confidence",
    "features_json",
    "decision",
    "security_id",
)


def timestamp(text):
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise ValueError("An explicit timezone is required")
    return value.astimezone(UTC)


def normalize(data, session, captured):
    if data["session"] != session.isoformat():
        raise ValueError("Export belongs to a different trading session")
    if (
        not isinstance(data["scanner_version"], str)
        or not data["scanner_version"].strip()
        or not isinstance(data["parameters"], dict)
    ):
        raise ValueError("Missing scanner configuration")
    source_time = timestamp(data["data_asof_utc"])
    if source_time > captured:
        raise ValueError("Source observation is in the future")
    status = data["status"]
    if status not in {"ok", "failed"} or not isinstance(data["signals"], list):
        raise ValueError("Invalid export status or signals")
    if status == "failed" and (data["signals"] or not data.get("error")):
        raise ValueError("Failed exports require an error and no signals")
    seen, records = set(), []
    for row in data["signals"]:
        # ACE SignalRecord plus a scanner decision. A score alone is not an inclusion.
        symbol = row["entity_id"]
        signal = row["signal_type"]
        key = symbol, signal, row["horizon"]
        if row["entity_type"] != "ticker" or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", symbol):
            raise ValueError("Expected a ticker signal")
        if not signal or key in seen or row["horizon"] not in {"daily_swing", "position"}:
            raise ValueError("Missing or duplicated signal identity")
        seen.add(key)
        when = timestamp(row["asof_ts"])
        if not source_time <= when <= captured:
            raise ValueError("Signal time inconsistent with source and capture time")
        if row["decision"] not in {"include", "exclude"} or not isinstance(row["features_json"], dict):
            raise ValueError("Missing explicit scanner decision or metrics")
        for field, limit in (("confidence", 1), ("score", 100)):
            if not math.isfinite(row[field]) or not 0 <= row[field] <= limit:
                raise ValueError(f"Invalid {field}")
        records.append({k: row.get(k) for k in SIGNAL_FIELDS} | {"asof_ts": when.isoformat()})
    return dict(
        scanner_version=data["scanner_version"],
        parameters=data["parameters"],
        data_asof_utc=source_time.isoformat(),
        signals=records,
        status=status if records or status == "failed" else "empty",
        error=data.get("error"),
    )


def archive(source: Path, root: Path, session: date, *, listings=None):
    if is_frozen_dataset_path(root):
        raise ValueError("Keep archives outside market data")
    if not us_equity_sessions(session, session):
        raise ValueError("Not a scheduled US equity session")
    raw = None
    try:
        raw = source.read_bytes()
        captured = datetime.now(UTC)
        data = normalize(json.loads(raw), session, captured)
        json.dumps(data, allow_nan=False)
        if listings is not None and data["status"] == "ok":
            ledger = listings.read_bytes()
            observed = {s["entity_id"]: None for s in data["signals"]}
            for records in events(ledger).values():
                state = listing_at(records, session, captured)
                if not state or state["status"] == "delisted" or state["symbol"] not in observed:
                    continue
                if observed[state["symbol"]]:
                    raise ValueError("Multiple current identities for one ticker")
                observed[state["symbol"]] = state
            for signal in data["signals"]:
                known = observed[signal["entity_id"]]
                if known and signal["security_id"] not in (None, known["security_id"]):
                    raise ValueError("Conflicting security identities")
            data["listing_asof"] = observed
            data["listings_sha256"] = hashlib.sha256(ledger).hexdigest()
    except (OSError, KeyError, TypeError, ValueError) as exc:
        captured = datetime.now(UTC)
        data = dict(status="failed", signals=[], error=f"{type(exc).__name__}: {exc}")
    local = captured.astimezone(NY)
    timely = local.date() == session and local.time() < time(9, 30)
    data.update(
        session=session.isoformat(),
        captured_utc=captured.isoformat(),
        before_open=timely,
        source_sha256=hashlib.sha256(raw).hexdigest() if raw is not None else None,
    )
    folder = root / session.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    path = folder / f"{captured:%H%M%S%fZ}-{hashlib.sha256(encoded).hexdigest()}.json"
    with path.open("xb") as dest:
        dest.write(encoded)
    return path, data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--session", required=True, type=date.fromisoformat)
    parser.add_argument("--listings", type=Path, help="Optional security-level event ledger (WP18b)")
    args = parser.parse_args()
    path, result = archive(args.source, args.archive, args.session, listings=args.listings)
    print(path, result["status"], "before_open", result["before_open"])
    if result["status"] == "failed" or not result["before_open"]:
        raise SystemExit(1)
