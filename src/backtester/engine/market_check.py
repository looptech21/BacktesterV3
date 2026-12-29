"""Read-only data gate shared by CLI, Design and the five-stage runner."""

from __future__ import annotations

import hashlib
import io
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd

from backtester.analysis.market_data import coverage_by_day, history_dates, history_sessions, session_row
from backtester.analysis.minute_audit import MARKET_HALTS, Halt, read_halts
from backtester.analysis.sessions import us_equity_sessions
from backtester.config import RunConfig
from backtester.engine.data_converter import (
    ConversionConfig,
    _prepare_frame,
    _quality_report,
    _symbol_stats,
    _symbol_year_files,
    source_interval_minutes,
)
from backtester.engine.historical import frozen_units, nominal_closes, read_listings, restore_units
from backtester.engine.selected_minutes import sha256_file
from backtester.engine.split_adjustments import SplitEvent, apply_backward_split_adjustments, load_split_events
from backtester.paths import is_frozen_dataset_path


def conversion_config(config: RunConfig, tickers: list[str]) -> ConversionConfig:
    data = config.data
    return ConversionConfig(
        parquet_root=data.parquet_root,
        lean_data_root=data.lean_data_root,
        cache_root=data.cache_root,
        tickers=tickers,
        start_date=config.period.start_date,
        end_date=config.period.end_date,
        timezone=data.timezone,
        rth_start=data.rth_start,
        rth_end=data.rth_end,
        source_layout=data.source_layout,
        lean_feed_scope=data.lean_feed_scope,
        split_adjustment_mode=data.split_adjustment_mode,
        split_events_file=data.split_events_file,
        split_adjust_volume=data.split_adjust_volume,
    )


def validate_settings(config: RunConfig, tickers: list[str]) -> None:
    if not tickers:
        raise ValueError(f"Universe mode '{config.universe.mode}' resolved zero symbols")
    if any(not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", s) for s in tickers):
        raise ValueError("Invalid stock symbol")
    if config.universe.mode == "all":
        raise ValueError("Historical universe eligibility not certified. Select an explicit fixed list.")
    if not config.runner.auto_convert_data:
        raise ValueError("Unverified external ZIPs are unsupported. Enable conversion.")
    if not config.execution.long_only:
        raise ValueError("Only long-only accounting has been implemented")
    if config.data.timestamp_alignment != "auto":
        raise ValueError("Only source interval-start timestamps with auto alignment are supported")
    if config.execution.exit_session_scope != "rth_only" or config.execution.order_session_scope != "rth_only":
        raise ValueError("Extended hours execution is not validated. Use rth_only for orders and exits.")
    if (config.data.timezone, config.data.rth_start, config.data.rth_end) != ("America/New_York", "09:30", "16:00"):
        raise ValueError("Only regular US equity hours in New York are validated")
    step = source_interval_minutes(config.data.parquet_root)
    for setup in (config.setups.episodic_pivot, config.setups.common_breakout):
        if not setup.enabled:
            continue
        if setup.ma_exit_execution == "moc":
            raise ValueError("MOC is disabled until auction timing is validated")
        if setup.reentry_after_stop and 5 % step:
            raise ValueError("Next-session re-entry needs a complete five-minute opening range")
        if any(minutes % step for minutes in setup.entry_ladder_minutes):
            raise ValueError(
                f"Entry windows must use whole {step}-minute bars. Select finer data or compatible windows."
            )
    ep = config.setups.episodic_pivot
    if ep.enabled and ep.opening_volume_window_minutes % step:
        raise ValueError("Opening volume window must use whole source bars")


def _aggregate(frame: pd.DataFrame) -> dict:
    # Match the exact price and volume precision that the converter publishes to LEAN.
    values = frame.loc[frame.regular, ["open", "high", "low", "close", "volume"]].astype(float)
    for key in ("open", "high", "low", "close"):
        values[key] = (values[key] * 10000).round() / 10000
    values["volume"] = values.volume.round()
    return (
        values.groupby(frame.trading_day)
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .to_dict("index")
    )


@lru_cache(maxsize=64)
def _inspect_file(
    path: Path,
    digest: str,
    symbol: str,
    year: int,
    step: int,
    start: date,
    end: date,
    scope: str,
    events: tuple[SplitEvent, ...],
    adjust_volume: bool,
    halts: tuple[Halt, ...],
    scale: float,
    opening_window: int,
    source_splits: tuple[SplitEvent, ...],
) -> tuple[list[dict], dict, str | None, str | None]:
    # Only compact daily summaries are cached. Every request hashes the file, even on a cache hit.
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError(f"Source changed while reading {path}")
    cfg = ConversionConfig(
        path.parent.parent,
        Path(),
        Path(),
        [symbol],
        start,
        end,
        "America/New_York",
        "09:30",
        "16:00",
        lean_feed_scope=scope,
    )
    raw = pd.read_parquet(io.BytesIO(payload))
    df = _prepare_frame(raw, cfg, symbol, year, step, _symbol_stats())
    if df.empty:
        return [], {}, None, None
    nominal = nominal_closes(df, source_splits)
    restore_units(df, scale)
    if events:
        df, _adjusted, _count = apply_backward_split_adjustments(
            df,
            symbol_col="ticker",
            local_day=df.trading_day,
            split_events={symbol: list(events)},
            adjust_volume=adjust_volume,
        )
    dates = us_equity_sessions(max(start, date(year, 1, 1)), min(end, date(year, 12, 31)))
    if set(df.trading_day) - set(dates):
        raise ValueError("Unexpected bars outside the exchange calendar")
    bars = df.set_index("source_start")
    days = coverage_by_day(bars, dates, step, list(halts))
    actual = df.loc[df.regular, "available"]
    first = actual.iloc[0].tz_convert("UTC").isoformat() if len(actual) else None
    last = actual.iloc[-1].tz_convert("UTC").isoformat() if len(actual) else None
    daily = _aggregate(df)
    for day, values in daily.items():
        values["nominal_close"] = nominal[day]
    if opening_window:
        minute = df.source_start.dt.hour * 60 + df.source_start.dt.minute - 570
        opening = df[df.regular & (minute < opening_window)]
        for day, group in opening.groupby("trading_day"):
            if set(minute.loc[group.index]) == set(range(0, opening_window, step)):
                daily[day]["opening_volume"] = float(group.volume.round().sum())
    return days, daily, first, last


def check_scenarios(scenarios: list[tuple[str, dict, RunConfig]]) -> list[tuple[list[str], dict]]:
    """Share one check across variants with identical source, lookback and timing requirements."""
    groups = {}
    for name, _, config in scenarios:
        cb, ep = config.setups.common_breakout, config.setups.episodic_pivot
        key = (
            config.data.model_dump_json(),
            config.universe.model_dump_json(),
            config.period,
            history_sessions(config),
            config.runner.auto_convert_data,
            config.execution.long_only,
            config.execution.order_session_scope,
            config.execution.exit_session_scope,
            tuple(
                (setup.ma_exit_execution, tuple(setup.entry_ladder_minutes), setup.reentry_after_stop)
                if setup.enabled else None
                for setup in (cb, ep)
            ),
            ep.opening_volume_window_minutes if ep.enabled else None,
            ep.opening_volume_basis if ep.enabled else None,
        )
        if key not in groups:
            groups[key] = ([], check_market_data(config))
        groups[key][0].append(name)
    return list(groups.values())


def check_market_data(config: RunConfig, tickers: list[str] | None = None) -> dict:
    """Return a serializable report even when no feed can be prepared."""
    report = {
        "mode": config.data.quality_mode,
        "source": str(config.data.parquet_root.resolve()),
        "start": str(config.period.start_date),
        "end": str(config.period.end_date),
        "warmup": config.use_warmup,
        "required_sessions": history_sessions(config),
        "split_adjustment_mode": config.data.split_adjustment_mode,
        "errors": [],
        "warnings": [],
        "symbols": {},
        "files": {},
        "history": {},
    }
    try:
        if config.universe.mode == "all":
            raise ValueError("Historical universe eligibility not certified. Select an explicit fixed list.")
        tickers = config.resolved_tickers() if tickers is None else tickers
        validate_settings(config, tickers)
        _inspect(config, conversion_config(config, tickers), report)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, OverflowError) as exc:
        report["errors"].append(str(exc))
    report["status"] = "blocked" if report["errors"] else "warning" if report["warnings"] else "ready"
    return report


def _inspect(config: RunConfig, cfg: ConversionConfig, report: dict) -> None:
    required = report["required_sessions"]
    prior = history_dates(cfg.start_date, required) if config.use_warmup else ()
    start = prior[0] if prior else cfg.start_date
    evaluation = us_equity_sessions(cfg.start_date, cfg.end_date)
    if not evaluation:
        raise ValueError("No trading sessions in evaluation period")
    step = source_interval_minutes(cfg.parquet_root)
    report.update(source_minutes=step, data_start=str(start), evaluation_sessions=len(evaluation))
    files = _symbol_year_files(cfg.parquet_root, set(cfg.tickers), start, cfg.end_date)
    meta = _quality_report(cfg, set(cfg.tickers), files, step)
    errors, warnings = report["errors"], report["warnings"]
    restricted = errors if report["mode"] == "acceptance" else warnings
    errors.extend(meta["errors"])
    warnings.extend(meta["warnings"])
    report["horizon"] = meta.get("build_horizon")
    report["universe"] = meta.get("universe", "fixed_list_only")
    selected = meta.get("selected_minutes", {})
    extracted = {entry["path"]: entry["sha256"] for entry in selected.get("outputs", [])}
    if selected and str(start) < selected["start_date"]:
        restricted.append("Warm-up starts before the selected minute extract")
    if required and not config.use_warmup:
        warnings.append(f"Warm-up disabled. Full lookbacks require {required} prior sessions")
    halts = {}
    report["market_halts"] = [
        {"start": h.start.isoformat(), "resume": h.resume.isoformat(), "reason": h.reason}
        for h in MARKET_HALTS
        if start <= h.start.date() <= cfg.end_date
    ]
    report["listing_coverage"] = "unverified_fixed_list"
    if listing_file := config.data.listing_history_file:
        report["files"][str(listing_file.resolve())] = sha256_file(listing_file)
        report["listings"] = read_listings(listing_file, cfg.tickers)
        report["listing_coverage"] = "as_of_scan"
    if config.data.halts_file:
        path = config.data.halts_file
        report["files"][str(path.resolve())] = sha256_file(path)
        halts = read_halts(path, cfg.tickers)
    report["split_adjusted_source"] = is_frozen_dataset_path(cfg.parquet_root)
    horizon = cfg.end_date
    if report["split_adjusted_source"]:
        if cfg.split_adjustment_mode != "none":
            raise ValueError("Cannot apply a second split adjustment to a prepared build")
        report["price_units"] = frozen_units(cfg.parquet_root, cfg.split_events_file, set(cfg.tickers), cfg.end_date)
        horizon = date.fromisoformat(report["price_units"]["horizon"])
    events = {}
    if cfg.split_events_file.is_file():
        digest = sha256_file(cfg.split_events_file)
        report["files"][str(cfg.split_events_file.resolve())] = digest
        if selected and selected.get("split_events_sha256") != digest:
            errors.append("Split source differs from selected minute manifest")
        if report["split_adjusted_source"] and digest != report["price_units"]["archive_sha256"]:
            raise ValueError("Split archive changed during preflight")
        events = load_split_events(cfg.split_events_file, tickers=set(cfg.tickers), end_date=horizon)
    elif cfg.split_adjustment_mode != "none":
        errors.append("Missing split source")
    else:
        restricted.append("No split archive available for cross-check")
    ep = config.setups.episodic_pivot
    opening = ep.opening_volume_window_minutes if ep.enabled and ep.opening_volume_basis == "same_window" else 0
    for key, name in (
        ("build_manifest_sha256", "build_manifest.json"),
        ("selected_minutes_sha256", "selected_minutes.json"),
    ):
        if key in meta:
            report["files"][str((cfg.parquet_root.parent.parent / "manifests" / name).resolve())] = meta[key]
    for sym in cfg.tickers:
        splits = tuple(e for e in events.get(sym, []) if start <= e.ex_date <= cfg.end_date)
        adjusted = report["split_adjusted_source"] or cfg.split_adjustment_mode == "splits_backward"
        if adjusted and len({e.ex_date for e in splits}) != len(splits):
            errors.append(f"{sym}: ambiguous split history")
        if adjusted and any(e.ex_date > evaluation[0] and not e.ratio_new_over_old.is_integer() for e in splits):
            errors.append(f"{sym}: fractional split during execution needs cash-in-lieu accounting")
        if splits and not adjusted:
            errors.append(f"{sym}: unadjusted split in data period")
        if splits and cfg.split_adjustment_mode == "splits_backward" and not cfg.split_adjust_volume:
            errors.append(f"{sym}: split-adjusted prices require consistent share volumes")
        apply_events = splits if cfg.split_adjustment_mode == "splits_backward" else ()
        summary = {
            "days": [],
            "first_bar_utc": None,
            "last_bar_utc": None,
            "splits": [{"date": str(s.ex_date), "factor": s.ratio_new_over_old} for s in splits],
            "adjusted_units": adjusted,
        }
        report["symbols"][sym] = summary
        rows, daily = {}, {}
        unreadable = set()
        for path in files:
            if path.parent.name.upper() != f"SYMBOL={sym}":
                continue
            year = int(path.stem.split("=")[1])
            try:
                digest = sha256_file(path)
                report["files"][str(path.resolve())] = digest
                if selected and digest != extracted.get(path.relative_to(cfg.parquet_root.parent.parent).as_posix()):
                    raise ValueError("Selected minute extract hash mismatch")
                days, bars, first, last = _inspect_file(
                    path,
                    digest,
                    sym,
                    year,
                    step,
                    start,
                    cfg.end_date,
                    cfg.lean_feed_scope,
                    apply_events,
                    cfg.split_adjust_volume,
                    tuple(halts.get(sym, [])),
                    report.get("price_units", {}).get("price_scale", {}).get(sym, 1),
                    opening,
                    tuple(events.get(sym, ())) if report["split_adjusted_source"] else (),
                )
                rows.update({day["date"]: day for day in days})
                daily.update(bars)
                if first and not summary["first_bar_utc"]:
                    summary["first_bar_utc"] = first
                if last:
                    summary["last_bar_utc"] = last
            except (OSError, ValueError, TypeError, KeyError) as exc:
                unreadable.add(year)
                errors.append(f"{sym} {year}: {exc}")
        summary["unreadable_years"] = sorted(unreadable)
        for day in (*prior, *evaluation):
            if day.year in unreadable:
                continue
            row = rows.get(str(day))
            if row is None:
                row = session_row(day, set(), step, halts.get(sym, []))
            summary["days"].append(dict(row, phase="warmup" if day < cfg.start_date else "evaluation"))
        missing = [d for d in summary["days"] if not d["regular_bars"]]
        gaps = [d for d in summary["days"] if d["unresolved_minutes"] or d["halt_conflicts"]]
        summary.update(
            missing_sessions=[d["date"] for d in missing],
            affected_days=len(gaps),
            missing_minutes=sum(d["missing_minutes"] for d in summary["days"]),
            unresolved_minutes=sum(d["unresolved_minutes"] for d in summary["days"]),
            halt_minutes=sum(d["halt_minutes"] for d in summary["days"]),
        )
        if evaluation[-1] not in daily and evaluation[-1].year not in unreadable:
            errors.append(f"{sym}: no regular bar on last session {evaluation[-1]}")
        if gaps:
            restricted.append(
                f"{sym}: {len(gaps)} sessions with unresolved gaps or halt conflicts, "
                f"{len(missing)} without regular bars"
            )
        history = [{"trading_day": str(d), **daily[d]} for d in prior if d in daily]
        report["history"][sym] = history
        summary["nominal_closes"] = {str(d): daily[d]["nominal_close"] for d in evaluation if d in daily}
        summary["warmup_sessions"] = len(history)
        if config.use_warmup and len(history) < required:
            restricted.append(f"{sym}: only {len(history)}/{required} warm-up sessions available")
