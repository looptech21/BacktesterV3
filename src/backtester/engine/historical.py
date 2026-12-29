"""Point-in-time inputs. Never use a later listing observation to fill an earlier gap."""

from __future__ import annotations

import csv
import json
import math
from datetime import UTC, date, datetime
from pathlib import Path

from backtester.engine.selected_minutes import sha256_file
from backtester.engine.split_adjustments import SplitEvent, load_split_events

# The original Linux manifest recorded size and mtime only. Pin the verified archive
# for this release so a relocated copy is independent of host timestamp precision.
_ORIGINAL_BUILD = "2c82fdac182601a42d8dbeb74ae05bd999bea50588ee919d38026bc6004ab5ac"
_ARCHIVES = {_ORIGINAL_BUILD: "abd0d4e907dcfa0332d3e7c96c4a74d5eb30c516ba9fe0d29a675140bead81f8"}


def frozen_units(root: Path, archive: Path, tickers: set[str], end: date) -> dict:
    """Translate the frozen build's units to end-of-run units before LEAN rounding."""
    manifests = root.parent.parent / "manifests"
    if (manifests / "selected_minutes.json").exists():
        raise ValueError("Conflicting prepared and selected raw minute manifests")
    manifest = json.loads((manifests / "build_manifest.json").read_bytes())
    if not isinstance(manifest, dict):
        raise ValueError("Invalid build manifest")
    horizon = date.fromisoformat(manifest["split_horizon_end_date"])
    if end > horizon:
        raise ValueError(f"Requested end exceeds build horizon {horizon}")
    pinned = _ARCHIVES.get(manifest.get("config_fingerprint"))
    declared = manifest.get("split_events_sha256")
    if pinned and declared and pinned != declared:
        raise ValueError("Conflicting split archive digests")
    expected = pinned or declared
    if not expected or not archive.is_file() or sha256_file(archive) != expected:
        raise ValueError("Frozen price units require the verified split archive used at build time")
    events = load_split_events(archive, tickers=tickers, end_date=horizon)
    if sha256_file(archive) != expected:
        raise ValueError("Split archive changed during inspection")
    scales = {}
    for symbol in sorted(tickers):
        changes = events.get(symbol, [])
        if len({s.ex_date for s in changes}) != len(changes):
            raise ValueError(f"{symbol}: ambiguous split history")
        # Reverse only splits AFTER the experiment. No second backward adjustment.
        scale = math.prod(s.ratio_new_over_old for s in changes if s.ex_date > end)
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError(f"{symbol}: invalid price basis")
        scales[symbol] = scale
    return {"horizon": str(horizon), "archive_sha256": expected, "price_scale": scales}


def nominal_closes(frame, changes: tuple[SplitEvent, ...]) -> dict[date, float]:
    """Recover the then-current share price directly from each unrounded source close.

    For a frozen build, changes extends to the build horizon, irrespective of
    experiment end. For raw inputs the source already quotes nominal prices.
    """
    closes = frame.loc[frame.regular].groupby("trading_day").close.last()
    return {
        day: float(price) * math.prod(s.ratio_new_over_old for s in changes if s.ex_date > day)
        for day, price in closes.items()
    }


def restore_units(frame, scale: float) -> None:
    """Operate only on the private conversion copy. Dollar turnover stays invariant."""
    if scale != 1:
        for key in ("open", "high", "low", "close"):
            frame[key] = frame[key] * scale
        frame["volume"] = frame["volume"] / scale
        if (frame.low <= 0.00005).any():
            raise ValueError("Restored price cannot be represented in LEAN")


def share_factor(changes: list[dict], day: date) -> float:
    """Number of end-of-run units in one nominal share on the given exchange date."""
    return math.prod(item["factor"] for item in changes if item["date"] > day.isoformat())


def read_listings(path: Path, tickers: list[str]) -> dict[str, list[dict]]:
    """CSV of state changes. Both effective date and actual publication are required."""
    rows = {ticker: [] for ticker in tickers}
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fields = {"symbol", "effective_date", "known_at_utc", "status"}
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError("Missing listing history columns")
        for row in reader:
            symbol = row["symbol"]
            if symbol not in rows:
                continue
            known = datetime.fromisoformat(row["known_at_utc"])
            effective = date.fromisoformat(row["effective_date"])
            status = row["status"]
            key = symbol, effective, known
            if known.tzinfo is None or status not in {"listed", "otc", "delisted"} or key in seen:
                raise ValueError(f"{symbol}: invalid or ambiguous listing observation")
            seen.add(key)
            rows[symbol].append(
                {"effective_date": str(effective), "known_at_utc": known.astimezone(UTC).isoformat(), "status": status}
            )
    return rows


def listing_at(records: list[dict], day: date, cutoff: datetime) -> dict | None:
    eligible = (
        row
        for row in records
        if row["effective_date"] <= day.isoformat() and datetime.fromisoformat(row["known_at_utc"]) <= cutoff
    )
    return max(eligible, key=lambda row: (row["effective_date"], row["known_at_utc"]), default=None)
