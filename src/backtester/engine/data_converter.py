"""Parquet to LEAN format data converter.

Converts OHLCV parquet data into LEAN equity minute zipped CSVs.
Supports incremental conversion via signature sidecars.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Literal
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from backtester.analysis.sessions import regular_close_minute, us_equity_sessions
from backtester.engine.historical import frozen_units, restore_units
from backtester.engine.selected_minutes import sha256_file
from backtester.engine.split_adjustments import (
    SplitAdjustmentError,
    apply_backward_split_adjustments,
    count_split_events,
    file_fingerprint,
    load_split_events,
    split_events_digest,
    symbol_split_digest,
)
from backtester.paths import SPLIT_EVENTS_FILE, is_frozen_dataset_path

CONVERTER_SIGNATURE_VERSION = "completed-bars-v4"
SourceLayout = Literal["symbol_year"]
LeanFeedScope = Literal["full", "rth"]


@dataclass(frozen=True)
class ConversionConfig:
    parquet_root: Path
    lean_data_root: Path
    cache_root: Path
    tickers: list[str]
    start_date: date
    end_date: date
    timezone: str
    rth_start: str
    rth_end: str
    source_layout: SourceLayout = "symbol_year"
    lean_feed_scope: LeanFeedScope = "full"
    split_adjustment_mode: str = "none"
    split_events_file: Path = SPLIT_EVENTS_FILE
    split_adjust_volume: bool = True


@dataclass(frozen=True)
class ConversionReport:
    converted_files: int
    skipped_files: int
    rows_written: int
    split_events_loaded: int = 0
    symbols_with_splits: int = 0
    rows_adjusted: int = 0
    unreadable_files: int = 0
    unreadable_file_samples: list[str] | None = None
    quality: dict[str, Any] = field(default_factory=dict)


def source_interval_minutes(parquet_root: Path) -> int:
    """Supported symbol/year folders contain bars labelled by interval start."""
    name = Path(parquet_root).name.lower().removeprefix("bars_")
    if name == "1d":
        raise ValueError("bars/1d is not supported for LEAN minute conversion")
    minutes = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "60m": 60}.get(name)
    if minutes is None:
        raise ValueError(f"Unknown intraday source interval for {parquet_root}")
    return minutes


def _symbol_year_files(parquet_root: Path, tickers: set[str], start: date, end: date) -> list[Path]:
    files: list[Path] = []
    years = set(range(start.year, end.year + 1))

    if tickers:
        for symbol in sorted(tickers):
            symbol_dir = parquet_root / f"symbol={symbol}"
            if not symbol_dir.exists():
                continue
            for path in sorted(symbol_dir.glob("year=*.parquet")):
                try:
                    year = int(path.stem.split("=", 1)[1])
                except Exception:
                    continue
                if year in years:
                    files.append(path)
    else:
        for path in sorted(parquet_root.glob("symbol=*/year=*.parquet")):
            try:
                year = int(path.stem.split("=", 1)[1])
            except Exception:
                continue
            if year in years:
                files.append(path)

    return files


def _normalize_source_frame(df: pd.DataFrame) -> pd.DataFrame:
    frame = df.copy()
    rename_map: dict[str, str] = {}
    if "ticker" not in frame.columns and "symbol" in frame.columns:
        rename_map["symbol"] = "ticker"
    if "timestamp" not in frame.columns and "ts_utc" in frame.columns:
        rename_map["ts_utc"] = "timestamp"
    if rename_map:
        frame = frame.rename(columns=rename_map)

    required = {"timestamp", "ticker", "open", "high", "low", "close", "volume"}
    if not required.issubset(set(frame.columns)):
        raise ValueError(f"missing columns: {sorted(required.difference(frame.columns))}")

    keep_cols = ["timestamp", "ticker", "open", "high", "low", "close", "volume"]
    if "is_rth" in frame.columns:
        keep_cols.append("is_rth")
    return frame[keep_cols].copy()


def _lean_zip_path(lean_root: Path, symbol: str, trading_day: date) -> Path:
    return lean_root / "equity" / "usa" / "minute" / symbol.lower() / f"{trading_day.strftime('%Y%m%d')}_trade.zip"


def _zip_meta_path(zip_path: Path) -> Path:
    return zip_path.with_name(f"{zip_path.name}.meta.json")


def _lean_member_name(symbol: str, trading_day: date) -> str:
    return f"{trading_day.strftime('%Y%m%d')}_{symbol.lower()}_minute_trade.csv"


def is_real_bar_end(lean_data_root: Path, symbol: str, timestamp_utc: datetime) -> bool:
    """Require the exact close of a row in the isolated exchange-time feed."""
    if timestamp_utc.tzinfo is None or timestamp_utc.second or timestamp_utc.microsecond:
        return False
    local = timestamp_utc.astimezone(ZoneInfo("America/New_York")) - timedelta(minutes=1)
    expected = str((local.hour * 60 + local.minute) * 60_000).encode() + b","
    path = _lean_zip_path(lean_data_root, symbol, local.date())
    if not path.is_file():
        return False
    with zipfile.ZipFile(path) as archive:
        csv_data = archive.read(_lean_member_name(symbol, local.date()))
    return any(row.startswith(expected) for row in csv_data.splitlines())


def _to_lean_csv_bytes(df: pd.DataFrame) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in df.itertuples(index=False):
        ts_est = row.timestamp_est
        ms_since_midnight = ((int(ts_est.hour) * 60 + int(ts_est.minute)) * 60 + int(ts_est.second)) * 1000 + int(
            ts_est.microsecond
        ) // 1000
        writer.writerow(
            [
                ms_since_midnight,
                int(round(float(row.open) * 10000.0)),
                int(round(float(row.high) * 10000.0)),
                int(round(float(row.low) * 10000.0)),
                int(round(float(row.close) * 10000.0)),
                int(round(float(row.volume))),
            ]
        )
    return out.getvalue().encode("utf-8")


def _verified_zip(path: Path, member: str, csv_bytes: bytes) -> bytes | None:
    """Compare the actual member and payload, even when metadata still matches."""
    try:
        payload = path.read_bytes()
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            if archive.namelist() == [member] and archive.read(member) == csv_bytes:
                return payload
    except (OSError, RuntimeError, zipfile.BadZipFile, zlib.error, EOFError, ValueError):
        pass
    return None


def _publish_day(
    cache_root: Path,
    path: Path,
    member: str,
    signature: dict[str, Any],
    csv_bytes: bytes,
    quality: dict,
) -> bool:
    """Copy verified bytes into a private feed. Never modify another run's ZIP."""
    meta = _zip_meta_path(path)
    if path.exists():
        if json.loads(meta.read_text(encoding="utf-8")) != signature or not _verified_zip(path, member, csv_bytes):
            raise ValueError(f"Existing feed differs or is corrupt. Use a fresh lean_data_root: {path}")
        return False

    key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    cached = cache_root / "completed-bars" / key[:2] / f"{key}.zip"
    payload = None
    if cached.is_file():
        payload = _verified_zip(cached, member, csv_bytes)
        if payload is None:
            quality["corrupt_cached_zips"] += 1
            quality["warnings"].append(f"Corrupt cache entry rebuilt: {cached}")
    converted = payload is None
    if converted:
        cached.parent.mkdir(parents=True, exist_ok=True)
        with (
            NamedTemporaryFile(dir=cached.parent, delete=False) as temp,
            zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive,
        ):
            archive.writestr(member, csv_bytes)
        Path(temp.name).replace(cached)
        payload = cached.read_bytes()

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as target:
        target.write(payload)
    with meta.open("x", encoding="utf-8") as target:
        json.dump(signature, target, sort_keys=True, indent=2)
    return converted


def _minute(value: str) -> int:
    parsed = time.fromisoformat(value)
    return parsed.hour * 60 + parsed.minute


def _prepare_frame(
    raw: pd.DataFrame,
    cfg: ConversionConfig,
    symbol: str,
    year: int,
    minutes: int,
    stats: dict,
) -> pd.DataFrame:
    df = _normalize_source_frame(raw)
    if df.empty or not df.ticker.astype(str).str.upper().eq(symbol).all():
        raise ValueError(f"empty file or wrong ticker for {symbol}")
    df["ticker"] = symbol
    start = pd.to_datetime(df.timestamp, utc=True, errors="raise").dt.tz_convert(cfg.timezone)
    if start.isna().any() or not start.dt.year.eq(year).all() or not start.dt.floor("min").eq(start).all():
        raise ValueError("timestamps must exist, match the exchange year and start at whole minutes")
    df["trading_day"] = start.dt.date
    df["source_start"] = start
    df = df.loc[df.trading_day.between(cfg.start_date, cfg.end_date)].sort_values("source_start").copy()
    if df.empty:
        return df
    duration = pd.Timedelta(minutes=minutes)
    overlaps = df.source_start.diff().lt(duration)
    if overlaps.any():
        examples = df.loc[overlaps, "source_start"].head(5).astype(str).tolist()
        raise ValueError(f"{int(overlaps.sum())} duplicate or overlapping source intervals at {examples}")

    # LEAN delivers a minute row at its end. A 09:30–09:35 bar must be
    # encoded at 09:34 so that its high and low first arrive at 09:35.
    df["available"] = df.source_start + duration
    df["timestamp_est"] = df.available - pd.Timedelta(minutes=1)
    start_minute = df.source_start.dt.hour * 60 + df.source_start.dt.minute
    end_minute = start_minute + minutes
    opening = _minute(cfg.rth_start)
    closing = df.trading_day.map(regular_close_minute).clip(upper=_minute(cfg.rth_end))
    mixed = ((start_minute < opening) & (end_minute > opening)) | ((start_minute < closing) & (end_minute > closing))
    stats["mixed_session_bars"] += int(mixed.sum())
    regular = (start_minute >= opening) & (end_minute <= closing)
    if "is_rth" in df:
        regular &= df.is_rth.eq(True)
    # Discard intervals that finish outside LEAN's extended-hours feed.
    extended = (end_minute > 4 * 60) & (end_minute <= 20 * 60)
    mask = regular if cfg.lean_feed_scope == "rth" else extended
    stats["excluded_bars"] += int((~mask).sum())
    df = df.loc[mask].copy()
    values = df[["open", "high", "low", "close", "volume"]].astype(float)
    if (
        not np.isfinite(values).all().all()
        or (values.low <= 0.00005).any()
        or (values.volume < 0).any()
        or (values.high < values[["open", "close"]].max(axis=1)).any()
        or (values.low > values[["open", "close"]].min(axis=1)).any()
    ):
        raise ValueError("invalid or unrepresentable OHLCV values")
    gaps = df.source_start.diff().gt(duration) & df.trading_day.eq(df.trading_day.shift())
    stats["intraday_gaps"] += int(gaps.sum())
    regular = regular.loc[mask]
    df["regular"] = regular
    stats["regular_hours_gaps"] += int((gaps & regular & regular.shift(fill_value=False)).sum())
    stats["regular_hours_rows"] += int(regular.sum())
    # Consecutive gaps cannot reveal a missing open, close or whole regular session.
    regular_days = df.loc[regular, "trading_day"]
    stats["regular_session_dates"].extend(day.isoformat() for day in regular_days.unique())
    if minutes == 1:
        # Count by day so rows outside the exchange calendar cannot mask a missing session.
        stats.setdefault("_regular_counts", {}).update(regular_days.value_counts().to_dict())
    opens = set(regular_days[start_minute.loc[regular_days.index] == opening])
    closes = set(regular_days[end_minute.loc[regular_days.index] == closing.loc[regular_days.index]])
    for day in df.trading_day.unique():
        if day not in opens or day not in closes:
            stats["incomplete_regular_sessions"].append(day.isoformat())
    return df


def _symbol_stats() -> dict:
    return {
        "session_dates": [],
        "regular_session_dates": [],
        "sessions": 0,
        "rows": 0,
        "intraday_gaps": 0,
        "regular_hours_gaps": 0,
        "regular_hours_rows": 0,
        "incomplete_regular_sessions": [],
        "mixed_session_bars": 0,
        "excluded_bars": 0,
    }


def _quality_report(cfg: ConversionConfig, symbols: set[str], files: list[Path], minutes: int) -> dict:
    quality: dict[str, Any] = {
        "version": CONVERTER_SIGNATURE_VERSION,
        "source_minutes": minutes,
        "source_timestamp": "interval_start",
        "available_at": "interval_end",
        "timezone": cfg.timezone,
        "lean_feed_scope": cfg.lean_feed_scope,
        "rth_start": cfg.rth_start,
        "rth_end": cfg.rth_end,
        "start_date": cfg.start_date.isoformat(),
        "end_date": cfg.end_date.isoformat(),
        "split_adjustment_mode": cfg.split_adjustment_mode,
        "first_real_bar_utc": {},
        "last_real_bar_utc": {},
        "inputs": [],
        "feature_files": [],
        "symbols": {},
        "errors": [],
        "warnings": [],
        "corrupt_cached_zips": 0,
        "universe": "fixed_list_only",
    }
    years = set(range(cfg.start_date.year, cfg.end_date.year + 1))
    found: dict[str, set[int]] = {s: set() for s in symbols}
    for path in files:
        found[path.parent.name.split("=", 1)[1].upper()].add(int(path.stem.split("=")[1]))
    for symbol in sorted(symbols):
        missing = sorted(years - found[symbol])
        quality["symbols"][symbol] = {"missing_years": missing, **_symbol_stats()}
        if missing:
            quality["errors"].append(f"{symbol}: missing parquet years {missing}")

    if cfg.parquet_root.parent.name == "bars":
        manifests = cfg.parquet_root.parent.parent / "manifests"
        # These files may be queried by LEAN independently of the bar ZIPs.
        # Record availability separately from runtime hit/miss counters.
        for path in files:
            for kind in ("indicators_daily", "features_premarket"):
                feature = manifests.parent / kind / path.relative_to(cfg.parquet_root)
                if feature.is_file():
                    quality["feature_files"].append(
                        {
                            "kind": kind,
                            "path": str(feature.resolve()),
                            "sha256": sha256_file(feature),
                        }
                    )
        build = manifests / "build_manifest.json"
        selected = manifests / "selected_minutes.json"
        if is_frozen_dataset_path(cfg.parquet_root):
            if selected.exists():
                raise ValueError("Conflicting prepared and selected raw minute manifests")
            manifest = json.loads(build.read_text(encoding="utf-8"))
            if not isinstance(manifest, dict):
                raise ValueError("Invalid build manifest")
            quality["build_manifest_sha256"] = sha256_file(build)
            horizon = date.fromisoformat(manifest["split_horizon_end_date"])
            quality["build_horizon"] = horizon.isoformat()
            if cfg.end_date > horizon:
                quality["errors"].append(f"Requested end exceeds build horizon {horizon}")
            if manifest.get("summary", {}).get("universe_filter_enabled"):
                quality["universe"] = "same_year_prefiltered"
                quality["warnings"].append("Annual preselection limits this dataset to fixed-symbol case studies")
        if selected.is_file():
            manifest = json.loads(selected.read_text(encoding="utf-8"))
            quality["selected_minutes"] = manifest
            quality["selected_minutes_sha256"] = sha256_file(selected)
            if (
                minutes != 1
                or manifest.get("source") != "selected_raw_minutes"
                or manifest.get("universe") != "fixed_list_only"
                or not symbols.issubset(manifest.get("symbols", []))
                or manifest.get("split_adjustment_mode") != cfg.split_adjustment_mode
                or not manifest.get("split_events_sha256")
                or not manifest.get("inputs")
                or not manifest.get("outputs")
            ):
                quality["errors"].append("Selected minute provenance is incomplete or inconsistent with this run")
            if manifest.get("session") == "rth" and cfg.lean_feed_scope != "rth":
                quality["errors"].append("RTH subset cannot provide a full feed")
            if cfg.start_date < date.fromisoformat(manifest["start_date"]) or (
                cfg.end_date > date.fromisoformat(manifest["end_date"])
            ):
                quality["errors"].append("Requested period exceeds selected minute extract")
    return quality


def _check_coverage(cfg: ConversionConfig, quality: dict) -> None:
    sessions = us_equity_sessions(cfg.start_date, cfg.end_date)
    expected = [day.isoformat() for day in sessions]
    opening, closing = _minute(cfg.rth_start), _minute(cfg.rth_end)
    for symbol, stats in quality["symbols"].items():
        if quality["source_minutes"] == 1:
            counts = stats.pop("_regular_counts", {})
            missing = {}
            for day in sessions:
                scheduled = max(0, min(regular_close_minute(day), closing) - opening)
                absent = scheduled - counts.get(day, 0)
                if absent:
                    missing[day.isoformat()] = absent
            stats["missing_regular_minutes_by_day"] = missing
            stats["missing_regular_minutes"] = sum(missing.values())
            if missing:
                quality["warnings"].append(
                    f"{symbol}: {sum(missing.values())} missing scheduled minutes across {len(missing)} sessions"
                )
        days = stats["regular_session_dates"]
        stats["sessions"] = len(days)
        stats["missing_sessions"] = sorted(set(expected) - set(days))
        if not days:
            quality["errors"].append(f"{symbol}: no matching real bars")
        elif expected and days[-1] < expected[-1]:
            quality["errors"].append(f"{symbol}: last real session {days[-1]} precedes {expected[-1]}")
        if stats["missing_sessions"] or stats["intraday_gaps"]:
            quality["warnings"].append(
                f"{symbol}: {len(stats['missing_sessions'])} missing sessions, "
                f"{stats['intraday_gaps']} intraday gaps, {stats['regular_hours_gaps']} within regular hours"
            )
        if stats["incomplete_regular_sessions"]:
            quality["warnings"].append(
                f"{symbol}: {len(stats['incomplete_regular_sessions'])} sessions missing the regular open or close"
            )
        if stats["mixed_session_bars"]:
            quality["warnings"].append(f"{symbol}: {stats['mixed_session_bars']} bars cross a session boundary")


def convert_parquet_to_lean(
    conv_config: ConversionConfig,
    *,
    progress_callback: object | None = None,
) -> ConversionReport:
    """Build a feed in a private destination, reusing only verified cache entries."""
    del progress_callback
    cfg = conv_config
    minutes = source_interval_minutes(cfg.parquet_root)
    if cfg.timezone != "America/New_York":
        raise ValueError("LEAN US equity minute CSVs require America/New_York exchange time")
    if cfg.source_layout != "symbol_year":
        raise ValueError(f"unsupported source_layout: {cfg.source_layout}")
    if cfg.lean_feed_scope not in {"full", "rth"}:
        raise ValueError(f"unsupported lean_feed_scope: {cfg.lean_feed_scope}")
    if cfg.split_adjustment_mode not in {"none", "splits_backward"}:
        raise ValueError(f"unsupported split_adjustment_mode: {cfg.split_adjustment_mode}")
    if is_frozen_dataset_path(cfg.parquet_root) and cfg.split_adjustment_mode != "none":
        raise ValueError("split adjustment must stay disabled for the frozen split-adjusted dataset")
    if any(
        is_frozen_dataset_path(path) or path.resolve().is_relative_to(cfg.parquet_root.resolve())
        for path in [cfg.lean_data_root, cfg.cache_root]
    ):
        raise ValueError("Keep the feed and cache outside the source dataset")

    symbols = {ticker.upper() for ticker in cfg.tickers}
    files = _symbol_year_files(cfg.parquet_root, symbols, cfg.start_date, cfg.end_date)
    if not files:
        raise ValueError(f"no symbol/year parquet files found under {cfg.parquet_root} for {sorted(symbols)}")
    if not symbols:
        symbols = {path.parent.name.split("=", 1)[1].upper() for path in files}
    if any(not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", symbol) for symbol in symbols):
        raise ValueError("Invalid stock symbol")
    quality = _quality_report(cfg, symbols, files, minutes)
    signature = {
        "version": CONVERTER_SIGNATURE_VERSION,
        "source_layout": cfg.source_layout,
        "lean_feed_scope": cfg.lean_feed_scope,
        "timezone": cfg.timezone,
        "rth_start": cfg.rth_start,
        "rth_end": cfg.rth_end,
        "source_minutes": minutes,
        "split_mode": cfg.split_adjustment_mode,
        "split_adjust_volume": cfg.split_adjust_volume,
    }
    split_events = {}
    if is_frozen_dataset_path(cfg.parquet_root):
        units = frozen_units(cfg.parquet_root, cfg.split_events_file, symbols, cfg.end_date)
        quality["price_units"] = units
        signature["price_units"] = units
    if cfg.split_adjustment_mode == "splits_backward":
        try:
            split_events = load_split_events(cfg.split_events_file, tickers=symbols, end_date=cfg.end_date)
        except SplitAdjustmentError as exc:
            raise RuntimeError(f"split adjustment enabled but split events could not be loaded: {exc}") from exc
        signature["split_source_fingerprint"] = file_fingerprint(cfg.split_events_file)
        signature["split_events_digest"] = split_events_digest(split_events)
        quality["split_events_sha256"] = sha256_file(cfg.split_events_file)

    converted = skipped = written = adjusted = 0
    unreadable = []
    split_symbols = set()
    expected_paths = set()
    minute_root = cfg.lean_data_root / "equity" / "usa" / "minute"
    existing = set(minute_root.glob("*/*.zip"))
    selected_hashes = {
        entry["path"]: entry["sha256"] for entry in quality.get("selected_minutes", {}).get("outputs", [])
    }
    for path in files:
        symbol = path.parent.name.split("=", 1)[1].upper()
        year = int(path.stem.split("=", 1)[1])
        stats = quality["symbols"][symbol]
        source = {"path": str(path.resolve()), "symbol": symbol, "year": year}
        quality["inputs"].append(source)
        try:
            # Digest the exact bytes passed to Parquet, including when mtime is preserved.
            payload = path.read_bytes()
            source["sha256"] = hashlib.sha256(payload).hexdigest()
            if selected_hashes and source["sha256"] != selected_hashes.get(
                path.relative_to(cfg.parquet_root.parent.parent).as_posix()
            ):
                raise ValueError("selected minute extract hash mismatch")
            df = _prepare_frame(pd.read_parquet(io.BytesIO(payload)), cfg, symbol, year, minutes, stats)
            if "price_units" in quality:
                restore_units(df, quality["price_units"]["price_scale"][symbol])
        except (ValueError, OSError, TypeError, KeyError) as exc:
            unreadable.append(str(path))
            source["error"] = str(exc)
            quality["errors"].append(f"{path}: {exc}")
            continue
        if df.empty:
            continue
        if symbol in split_events:
            df, _, count = apply_backward_split_adjustments(
                df,
                symbol_col="ticker",
                local_day=df["trading_day"],
                split_events=split_events,
                adjust_volume=cfg.split_adjust_volume,
            )
            adjusted += count
            split_symbols.add(symbol)
        first = df.available.iloc[0].tz_convert("UTC").isoformat()
        last = df.available.iloc[-1].tz_convert("UTC").isoformat()
        quality["first_real_bar_utc"].setdefault(symbol, first)
        quality["last_real_bar_utc"][symbol] = last
        stats["rows"] += len(df)
        stats["session_dates"].extend(day.isoformat() for day in df.trading_day.unique())
        source.update(rows=len(df), first_real_bar_utc=first, last_real_bar_utc=last)
        for day, group in df.groupby("trading_day"):
            target = _lean_zip_path(cfg.lean_data_root, symbol, day)
            if existing and target not in existing:
                raise ValueError("Cannot extend an existing feed. Use a fresh lean_data_root")
            expected_paths.add(target)
            day_signature = {
                **signature,
                "symbol": symbol,
                "trading_day": day.isoformat(),
                "source_path": source["path"],
                "source_sha256": source["sha256"],
                "symbol_split_digest": symbol_split_digest(split_events.get(symbol, [])),
            }
            if _publish_day(
                cfg.cache_root,
                target,
                _lean_member_name(symbol, day),
                day_signature,
                _to_lean_csv_bytes(group),
                quality,
            ):
                converted += 1
                written += len(group)
            else:
                skipped += 1

    if len(unreadable) == len(files):
        raise RuntimeError(f"all candidate parquet files were unreadable: {quality['errors'][:5]}")
    if not expected_paths:
        raise ValueError("no LEAN bars matched the selected symbols, dates and session")
    if existing - expected_paths:
        raise ValueError("Unexpected ZIP in existing feed. Use a fresh lean_data_root")
    _check_coverage(cfg, quality)
    return ConversionReport(
        converted_files=converted,
        skipped_files=skipped,
        rows_written=written,
        split_events_loaded=count_split_events(split_events),
        symbols_with_splits=len(split_symbols),
        rows_adjusted=adjusted,
        unreadable_files=len(unreadable),
        unreadable_file_samples=unreadable[:20],
        quality=quality,
    )
