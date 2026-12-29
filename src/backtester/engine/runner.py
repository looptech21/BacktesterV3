"""5-stage pipeline orchestrator.

Orchestrates: Convert Data → Run LEAN → Parse Results → Match Trades → Compute Metrics.
This is the single interface between the GUI and the engine.
"""

from __future__ import annotations

import json
import platform
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal
from zoneinfo import ZoneInfo

from backtester.analysis.setup_decisions import build_and_persist_setup_decision_artifacts
from backtester.config import RunConfig
from backtester.engine.data_converter import convert_parquet_to_lean
from backtester.engine.lean_ingest import load_lean_fills
from backtester.engine.lean_runner import LeanResult, run_lean
from backtester.engine.market_check import check_market_data
from backtester.engine.market_check import conversion_config as _to_conversion_config
from backtester.engine.market_check import validate_settings as _preflight
from backtester.engine.selected_minutes import sha256_file
from backtester.engine.trade_matcher import MatchingResult, match_trades_fifo
from backtester.experiment import execution_evidence, experiment_id, source_fingerprint
from backtester.io_utils import write_json

# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StageResult:
    stage: str
    status: Literal["ok", "skipped", "error"]
    duration_ms: int
    detail: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass(frozen=True)
class RunResult:
    experiment_id: str
    run_name: str
    run_dir: Path
    config: RunConfig
    trades: list[dict[str, Any]]
    metrics: dict[str, Any]
    manifest: dict[str, Any]
    status: Literal["ok", "error", "skipped"]
    stages: list[StageResult] = field(default_factory=list)
    error: str | None = None


# ---------------------------------------------------------------------------
# Progress callback protocol
# ---------------------------------------------------------------------------

ProgressCallback = Callable[[str, str, float | None], None]
"""progress_callback(stage_name, message, fraction_or_none)"""


# ---------------------------------------------------------------------------
# Run directory management
# ---------------------------------------------------------------------------


def _build_run_dir(output_root: Path, run_name: str, exp_id: str) -> Path:
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = output_root / f"{run_name}_{ts}_{exp_id[:10]}"
    idx = 0
    while True:
        candidate = run_dir if idx == 0 else output_root / f"{run_name}_{ts}_{exp_id[:10]}_{idx}"
        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            idx += 1


# ---------------------------------------------------------------------------
# Pipeline stages
# ---------------------------------------------------------------------------


def _stage_convert(
    config: RunConfig,
    tickers: list[str],
    run_dir: Path,
    *,
    progress: ProgressCallback | None = None,
    dry_run: bool = False,
) -> StageResult:
    """Stage 1: Convert parquet OHLCV data to LEAN minute format."""
    if dry_run:
        return StageResult(stage="convert", status="skipped", duration_ms=0, detail={"reason": "dry_run"})

    if progress:
        progress("convert", "Converting parquet data to LEAN format...", None)

    t0 = perf_counter()
    try:
        from dataclasses import replace

        check = check_market_data(config, tickers)
        write_json(
            run_dir / "data_quality.json",
            {"preflight": check, "errors": check["errors"], "warnings": check["warnings"]},
        )
        if check["errors"]:
            raise ValueError(" | ".join(check["errors"][:10]))
        conv_config = replace(_to_conversion_config(config, tickers), lean_data_root=run_dir / "lean_data")
        report = convert_parquet_to_lean(conv_config)
        report.quality["preflight"] = check
        if report.quality.get("price_units") != check.get("price_units"):
            report.quality["errors"].append("Price units changed after data check")
        report.quality["warnings"].extend(w for w in check["warnings"] if w not in report.quality["warnings"])
        if any(check["files"].get(i["path"]) != i.get("sha256") for i in report.quality["inputs"]) or any(
            not Path(path).is_file() or sha256_file(Path(path)) != digest for path, digest in check["files"].items()
        ):
            report.quality["errors"].append("Sources changed after data check")
        if report.quality["errors"]:
            check["status"] = "blocked"
            check["errors"].extend(report.quality["errors"])
        write_json(run_dir / "data_quality.json", report.quality)
        if report.quality["errors"] or report.unreadable_files:
            raise ValueError(f"Invalid source data: {report.quality['errors'][:10]}")
        duration = int((perf_counter() - t0) * 1000)
        return StageResult(
            stage="convert",
            status="ok",
            duration_ms=duration,
            detail={
                "converted_files": report.converted_files,
                "skipped_files": report.skipped_files,
                "rows_written": report.rows_written,
                "split_events_loaded": report.split_events_loaded,
                "symbols_with_splits": report.symbols_with_splits,
                "rows_adjusted": report.rows_adjusted,
                "unreadable_files": report.unreadable_files,
                "unreadable_file_samples": report.unreadable_file_samples or [],
                "source_layout": conv_config.source_layout,
                "lean_feed_scope": conv_config.lean_feed_scope,
                "source_minutes": report.quality["source_minutes"],
            },
        )
    except Exception as exc:
        duration = int((perf_counter() - t0) * 1000)
        return StageResult(stage="convert", status="error", duration_ms=duration, error=str(exc))


def _stage_lean(
    config: RunConfig,
    run_dir: Path,
    exp_id: str,
    repo_root: Path,
    *,
    progress: ProgressCallback | None = None,
    dry_run: bool = False,
) -> tuple[StageResult, LeanResult | None]:
    """Stage 2: Execute LEAN via Docker."""
    if progress:
        progress("lean", "Running LEAN engine...", None)

    t0 = perf_counter()
    try:
        result = run_lean(config, run_dir, exp_id, repo_root, dry_run=dry_run)
        duration = int((perf_counter() - t0) * 1000)

        if result.status == "dry_run":
            return StageResult(
                stage="lean", status="skipped", duration_ms=duration, detail={"reason": "dry_run"}
            ), result
        if result.status == "ok":
            return StageResult(
                stage="lean",
                status="ok",
                duration_ms=duration,
                detail={"runner": result.runner, "returncode": result.returncode, "image": result.image},
            ), result
        elif result.status == "skipped":
            return StageResult(
                stage="lean",
                status="skipped",
                duration_ms=duration,
                detail={"runner": result.runner, "reason": result.error or "no runner available"},
            ), result
        else:
            return StageResult(
                stage="lean",
                status="error",
                duration_ms=duration,
                error=result.error,
                detail={"runner": result.runner, "returncode": result.returncode},
            ), result
    except Exception as exc:
        duration = int((perf_counter() - t0) * 1000)
        return StageResult(stage="lean", status="error", duration_ms=duration, error=str(exc)), None


def _stage_parse(
    run_dir: Path,
    *,
    progress: ProgressCallback | None = None,
) -> tuple[StageResult, list[dict[str, Any]]]:
    """Stage 3: Parse LEAN output JSON into normalized fills."""
    if progress:
        progress("parse", "Parsing LEAN output...", None)

    t0 = perf_counter()
    try:
        fills = load_lean_fills(run_dir)
        duration = int((perf_counter() - t0) * 1000)
        return StageResult(
            stage="parse",
            status="ok",
            duration_ms=duration,
            detail={"num_fills": len(fills)},
        ), fills
    except Exception as exc:
        duration = int((perf_counter() - t0) * 1000)
        return StageResult(stage="parse", status="error", duration_ms=duration, error=str(exc)), []


def _stage_match(
    fills: list[dict[str, Any]],
    *,
    progress: ProgressCallback | None = None,
) -> tuple[StageResult, MatchingResult]:
    """Stage 4: FIFO fill matching into round-trip trades."""
    if progress:
        progress("match", "Matching fills into trades...", None)

    t0 = perf_counter()
    try:
        result = match_trades_fifo(fills)
        duration = int((perf_counter() - t0) * 1000)
        return StageResult(
            stage="match",
            status="error" if result.violations else "ok",
            error=f"{len(result.violations)} matching violations" if result.violations else None,
            duration_ms=duration,
            detail={
                "num_fills": result.num_fills,
                "num_closed_trades": result.num_closed_trades,
                "num_open_lots_end": result.num_open_lots_end,
                "open_qty_end": result.open_qty_end,
                "violations_count": len(result.violations),
            },
        ), result
    except Exception as exc:
        duration = int((perf_counter() - t0) * 1000)
        empty = MatchingResult(trades=[], num_fills=0, num_closed_trades=0, num_open_lots_end=0, violations=[])
        return StageResult(stage="match", status="error", duration_ms=duration, error=str(exc)), empty


def _check_execution(
    run_dir: Path,
    fills: list[dict],
    matching: MatchingResult,
    config: RunConfig,
    exp_id: str,
) -> list[str]:
    from collections import Counter

    from backtester.engine.data_converter import is_real_bar_end
    from backtester.engine.historical import share_factor
    from backtester.engine.lean_ingest import reconcile_lean_events, reconcile_order_journals

    issues = reconcile_lean_events(run_dir, fills, max_error_rate=config.execution.max_order_error_rate)
    issues.extend(reconcile_order_journals(run_dir, fills))
    if config.execution.force_flatten_on_end and matching.open_qty_end:
        issues.append("Mandatory end-of-run liquidation incomplete")
    quantities = Counter()
    commissions = Counter()
    check = json.loads((run_dir / "data_quality.json").read_bytes())["preflight"]
    for item in fills:
        fill_day = datetime.fromisoformat(item["fill_ts_utc"]).astimezone(ZoneInfo("America/New_York")).date()
        if not config.period.start_date <= fill_day <= config.period.end_date:
            issues.append(f"Fill outside evaluation period: {item['order_id']}")
        details = check["symbols"][item["symbol"]]
        units = share_factor(details["splits"], fill_day) if details.get("adjusted_units") else 1
        if item["qty"] % units:
            issues.append(f"Fractional nominal execution for order {item['order_id']}")
        quantities[item["order_id"]] += item["qty"] / units
        commissions[item["order_id"]] += item["fee"]
        if item["experiment_id"] != exp_id:
            issues.append(f"Wrong experiment in fill {item['order_id']}")
        if not is_real_bar_end(run_dir / "lean_data", item["symbol"], datetime.fromisoformat(item["fill_ts_utc"])):
            issues.append(f"Fill without corresponding source bar: {item['order_id']}")
    for oid, quantity in quantities.items():
        target = max(config.execution.min_commission, quantity * config.execution.commission_per_share)
        if abs(commissions[oid] - target) > 1e-8:
            issues.append(f"Commission differs from configured amount for order {oid}")
    debug = json.loads((run_dir / "lean_runtime_debug.json").read_bytes())
    if config.use_warmup:
        expected = {symbol: len(rows) for symbol, rows in check["history"].items()}
        if debug.get("warmup_sessions") != expected:
            issues.append("LEAN warm-up history differs from the preflight")
        if debug.get("precomputed_indicator_hits") != 0:
            issues.append("Extended-session indicators in regular-close scan")
    positions = Counter()
    for lot in matching.open_lots:
        positions[lot["symbol"]] += lot["remaining_qty"]
    for key in ("local_positions_end", "lean_positions_end"):
        if debug.get(key) != dict(positions):
            issues.append(f"Unreconciled final holdings: {key}")
    return issues


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------


def _build_manifest(
    *,
    exp_id: str,
    config: RunConfig,
    run_dir: Path,
    stages: list[StageResult],
    trades: list[dict[str, Any]],
    metrics: dict[str, Any],
    tickers: list[str],
    status: str,
) -> dict[str, Any]:
    return {
        "experiment_id": exp_id,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "schema_version": config.schema_version,
        "run_name": config.run_name,
        "run_dir": str(run_dir),
        "status": status,
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
        },
        "parameters": config.model_dump(mode="json"),
        "universe": tickers,
        "stages": [
            {
                "stage": s.stage,
                "status": s.status,
                "duration_ms": s.duration_ms,
                "detail": s.detail,
                "error": s.error,
            }
            for s in stages
        ],
        "metrics_summary": metrics,
        "num_trades": len(trades),
    }


def run_pipeline(
    config: RunConfig,
    *,
    repo_root: Path | None = None,
    output_root: Path | None = None,
    progress_callback: ProgressCallback | None = None,
    dry_run: bool = False,
) -> RunResult:
    """Execute the full 5-stage backtesting pipeline.

    Stages:
        1. Convert Data — Parquet to LEAN format (incremental)
        2. Run LEAN — Docker execution
        3. Parse Results — Extract fills from LEAN output
        4. Match Trades — FIFO fill matching
        5. Compute Metrics — Win rate, PF, drawdown, etc.
    """
    if repo_root is None:
        repo_root = Path.cwd()

    if output_root is None:
        output_root = Path(config.output.dir).resolve()

    run_dir = _build_run_dir(output_root, config.run_name, experiment_id(config))
    exp_id = experiment_id(config)
    write_json(run_dir / "run_config.json", config.model_dump(mode="json"))
    stages: list[StageResult] = []
    trades: list[dict] = []
    tickers: list[str] = []
    metrics: dict = {}
    quality: dict = {}
    image = None
    source = source_fingerprint(repo_root)

    def finish(status, failure=None):
        evidence = execution_evidence(repo_root, config, tickers, image, quality, source=source)
        if status == "ok" and source_fingerprint(repo_root)["source_sha256"] != source["source_sha256"]:
            status, failure = "error", "Source code changed during execution"
            stages[-1] = StageResult("metrics", "error", stages[-1].duration_ms, error=failure)
        if status != "ok":
            metrics.update(quality_status="invalid", quality_reasons=[failure or status])
        metrics["comparison_evidence"] = {k: evidence[k] for k in ("source_sha256", "data_sha256", "image", "tickers")}
        if metrics.get("comparison_basis"):
            metrics["comparison_basis"]["universe"] = list(tickers)
        if any(s.stage == "metrics" for s in stages):
            write_json(run_dir / "metrics_summary.json", metrics)
        manifest = _build_manifest(
            exp_id=exp_id,
            config=config,
            run_dir=run_dir,
            stages=stages,
            trades=trades,
            metrics=metrics,
            tickers=tickers,
            status=status,
        )
        manifest["execution_evidence"] = evidence
        if check := quality.get("preflight"):
            manifest["data_check"] = {
                k: v for k, v in check.items() if k not in ("symbols", "history", "files", "listings")
            }
            manifest["data_check"]["symbols"] = {
                sym: {k: v for k, v in item.items() if k != "days"} for sym, item in check["symbols"].items()
            }
        manifest["quality_status"] = metrics["quality_status"]
        manifest["quality_reasons"] = metrics["quality_reasons"]
        write_json(run_dir / "run_manifest.json", manifest)
        return RunResult(exp_id, config.run_name, run_dir, config, trades, metrics, manifest, status, stages, failure)

    try:
        if dry_run or config.universe.mode != "all":
            tickers = config.resolved_tickers()
        if dry_run and not tickers:
            _preflight(config, tickers)
    except Exception as exc:
        stages.append(StageResult("convert", "error", 0, error=str(exc)))
        return finish("error", str(exc))
    convert = _stage_convert(config, tickers, run_dir, progress=progress_callback, dry_run=dry_run)
    stages.append(convert)
    report = run_dir / "data_quality.json"
    if report.is_file():
        quality = json.loads(report.read_bytes())
    if convert.status == "error":
        return finish("error", convert.error)
    runtime = config.model_copy(
        update={
            "universe": config.universe.model_copy(
                update={"mode": "custom_list", "tickers_csv": None, "tickers": tickers}
            ),
            "data": config.data.model_copy(update={"lean_data_root": run_dir / "lean_data"}),
        }
    )
    lean, response = _stage_lean(runtime, run_dir, exp_id, repo_root, progress=progress_callback, dry_run=dry_run)
    image = response.image if response else None
    stages.append(lean)
    if lean.status != "ok":
        return finish(lean.status, lean.error or lean.detail.get("reason"))
    parse, fills = _stage_parse(run_dir, progress=progress_callback)
    stages.append(parse)
    if parse.status != "ok":
        return finish("error", parse.error)
    write_json(run_dir / "lean_fills_normalized.json", fills)
    match, matched = _stage_match(fills, progress=progress_callback)
    stages.append(match)
    trades = matched.trades
    write_json(run_dir / "trades.json", trades)
    write_json(run_dir / "open_lots.json", matched.open_lots)
    if matched.violations:
        write_json(run_dir / "matching_violations.json", matched.violations)
    try:
        issues = _check_execution(run_dir, fills, matched, config, exp_id)
    except Exception as exc:
        issues = [f"Reconciliation incomplete: {exc}"]
    match.detail["execution_issues"] = issues
    if issues or match.status == "error":
        message = match.error or issues[0]
        stages[-1] = StageResult("match", "error", match.duration_ms, match.detail, message)
        return finish("error", message)

    reasons = list(quality.get("warnings", []))
    decisions = []
    try:
        from backtester.engine.lean_ingest import _load_json_list

        _load_json_list(run_dir / "setup_trace.json")
        artifacts = build_and_persist_setup_decision_artifacts(run_dir)
        decisions = artifacts["setup_decisions"]
        match.detail.update(
            setup_decisions_count=len(decisions),
            scanner_rejections_count=len(artifacts["scanner_rejections"]),
            setup_decisions_status_counts=artifacts["setup_decision_summary"]["status_counts"],
        )
    except Exception as exc:
        message = f"Setup decisions unavailable: {exc}"
        stages[-1] = StageResult("match", "error", match.duration_ms, match.detail, message)
        return finish("error", message)
    t0 = perf_counter()
    try:
        from backtester.analysis.metrics import compute_run_metrics

        if progress_callback:
            progress_callback("metrics", "Reconciling portfolio and trade metrics...", None)
        marks = json.loads((run_dir / "QM_MVP.json").read_bytes())["charts"]["Strategy Equity"]["series"]["Equity"][
            "values"
        ]
        if not isinstance(marks, list) or not marks:
            raise ValueError("Missing portfolio equity history")
        sessions = sorted(
            set.intersection(*(set(symbol["regular_session_dates"]) for symbol in quality["symbols"].values()))
        )
        metrics = compute_run_metrics(
            trades, fills=fills, run_dir=run_dir, config=config, setup_decisions=decisions, source_sessions=sessions
        )
        debug = json.loads((run_dir / "lean_runtime_debug.json").read_bytes())
        metrics["peak_position_fraction"] = debug.get("peak_position_fraction", {})
        closing = debug.get("closing_position_fraction", {})
        limit = config.execution.max_overnight_fraction
        metrics["overnight_limit_breaches"] = [
            {"day": day, "symbol": symbol, "fraction": weight, "limit": limit}
            for day, positions in closing.items()
            for symbol, weight in positions.items()
            if limit is not None and weight > limit
        ]
        if metrics["overnight_limit_breaches"]:
            reasons.append("Position above overnight target at close. Check overnight_limit_breaches.")
        reasons.extend(metrics.get("portfolio_reasons", []))
        if metrics.get("portfolio_status") != "complete":
            reasons.append("Portfolio coverage incomplete")
        if not image:
            reasons.append("Unknown image")
        if matched.open_qty_end:
            reasons.append("Open position at end of period")
        if not trades:
            reasons.append("No closed trades")
        # Universe membership derived from annual summaries cannot certify a historical selection.
        root = Path(config.data.parquet_root).parent.parent
        if not (root / "manifests" / "selected_minutes.json").is_file():
            reasons.append("Fixed-list diagnostics only: historical eligibility not independently established")
        # No strategy/data scope has yet passed the independent M4 review.
        reasons.append("M4 strategy validation pending. Diagnostic use only.")
        metrics["quality_status"] = "no_trades" if not fills else "restricted"
        metrics["quality_reasons"] = list(dict.fromkeys(reasons))
        stages.append(StageResult("metrics", "ok", int((perf_counter() - t0) * 1000), {"num_trades": len(trades)}))
    except Exception as exc:
        stages.append(StageResult("metrics", "error", int((perf_counter() - t0) * 1000), error=str(exc)))
        return finish("error", str(exc))
    return finish("ok")
