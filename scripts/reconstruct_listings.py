"""WP18b. Build diagnostic as-of membership from security-level events, without price availability filters."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

from backtester.analysis.market_data import history_dates
from backtester.analysis.sessions import us_equity_sessions
from backtester.engine.algorithm.exit_engine import regular_close_utc
from backtester.engine.historical import listing_at
from backtester.paths import is_frozen_dataset_path

FIELDS = ("security_id", "symbol", "effective_date", "known_at_utc", "status")


def events(payload: bytes):
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
    if not set(FIELDS).issubset(reader.fieldnames or []):
        raise ValueError("Missing security identity or event fields")
    records = defaultdict(list)
    seen = set()
    for row in reader:
        key = row["security_id"]
        when = datetime.fromisoformat(row["known_at_utc"])
        effective = date.fromisoformat(row["effective_date"])
        if (
            not key.strip()
            or key != key.strip()
            or when.tzinfo is None
            or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", row["symbol"])
        ):
            raise ValueError(f"Invalid identity, publication time or symbol at row {reader.line_num}")
        if row["status"] not in {"listed", "otc", "delisted"} or (key, effective, when) in seen:
            raise ValueError(f"Invalid or ambiguous listing event at row {reader.line_num}")
        seen.add((key, effective, when))
        records[key].append(
            {k: row[k] for k in FIELDS}
            | {"effective_date": effective.isoformat(), "known_at_utc": when.astimezone(UTC).isoformat()}
        )
    if not records:
        raise ValueError("Empty listing ledger")
    return records


def snapshots(records, start, end):
    """Only announcements available by the previous regular close qualify."""
    days = us_equity_sessions(start, end)
    if not days:
        raise ValueError("No scheduled session")
    prior = history_dates(days[0], 1)
    if not prior:
        raise ValueError("No supported previous session")
    previous = {}
    last_identity = {}
    for day, scan in zip(days, prior + days[:-1], strict=True):
        cutoff = regular_close_utc(scan)
        active = {}
        for history in records.values():
            event = listing_at(history, day, cutoff)
            if event is None or event["status"] == "delisted":
                continue
            symbol = event["symbol"]
            if symbol in active:
                raise ValueError(f"{day}: overlapping identities for {symbol}")
            active[symbol] = event
        # Removing an alias stops selection but never fabricates a liquidation price.
        for symbol in sorted(set(active) | set(previous)):
            current = active.get(symbol)
            old = previous.get(symbol)
            if current == old:
                continue
            identity = (current or old)["security_id"]
            source = current or listing_at(records[identity], day, cutoff)
            # "delisted" deactivates the old ticker in a symbol-only history.
            # Keep the reason and successor separate from true delistings.
            status = current["status"] if current else "delisted"
            reason = "alias_retired" if not current and source["symbol"] != symbol else status
            yield dict(
                symbol=symbol,
                effective_date=str(day),
                known_at_utc=cutoff.isoformat(),
                status=status,
                security_id=identity,
                previous_id=last_identity.get(symbol, ""),
                reason=reason,
                source_symbol=source["symbol"],
                source_known_at_utc=source["known_at_utc"],
            )
            last_identity[symbol] = identity
        previous = active


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    a = parser.parse_args()
    if is_frozen_dataset_path(a.output):
        raise ValueError("Keep diagnostics outside the prepared dataset")
    source = a.ledger.read_bytes()
    rows = list(snapshots(events(source), a.start, a.end))
    a.output.mkdir(parents=True, exist_ok=False)
    with (a.output / "listing_history.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=[*FIELDS, "previous_id", "reason", "source_symbol", "source_known_at_utc"]
        )
        writer.writeheader()
        writer.writerows(rows)
    changes = [row for row in rows if row["previous_id"] and row["previous_id"] != row["security_id"]]
    report = dict(
        start=str(a.start),
        end=str(a.end),
        source_sha256=hashlib.sha256(source).hexdigest(),
        events=len(rows),
        symbol_reassignments=changes,
        status="diagnostic_only",
        limitation="Membership only. No certification of delisting proceeds, identity continuity or coverage.",
    )
    (a.output / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
