"""Compare runs with compatible daily valuations and a shared execution basis."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from backtester.analysis.metrics import ANNUAL_SESSIONS, METHOD
from backtester.analysis.sessions import us_equity_sessions
from backtester.experiment import canonical_json

if TYPE_CHECKING:
    from backtester.gui.state import RunSummary


RANK_METRICS = {
    "total_return": "Total return",
    "cagr": "CAGR",
    "sharpe": "Daily Sharpe",
    "max_drawdown_pct": "Lowest drawdown",
}


@dataclass
class RunComparison:
    ranked: list[RunSummary]
    excluded: list[tuple[RunSummary, str]]
    groups: dict[str, str]
    selected_group: str | None


def _finite(value: Any) -> bool:
    return type(value) in (float, int) and math.isfinite(value)


def _verified_basis(metrics: dict[str, Any]) -> bool:
    evidence = metrics.get("comparison_evidence")
    basis = metrics.get("comparison_basis")
    if not isinstance(evidence, dict) or not isinstance(basis, dict):
        return False
    tickers = evidence.get("tickers")
    digest = r"[a-f0-9]{64}"
    return bool(
        all(re.fullmatch(digest, str(evidence.get(key))) for key in ("source_sha256", "data_sha256"))
        and re.fullmatch(r"(?:[^\s@]+@)?sha256:" + digest, str(evidence.get("image")))
        and isinstance(tickers, list)
        and tickers
        and all(isinstance(t, str) and t.strip() for t in tickers)
        and len(set(tickers)) == len(tickers)
        and tickers == basis.get("universe")
    )


def _exclusion(run: RunSummary, metric: str) -> str:
    m = run.metrics or {}
    if run.status != "ok" or run.error:
        return run.error or run.status
    if m.get("quality_status") != "verified" or m.get("quality_reasons"):
        return " · ".join(m.get("quality_reasons") or []) or m.get("quality_status") or "Unverified historical run"
    if not _verified_basis(m):
        return "Missing or inconsistent execution evidence"
    if any(not _finite(m.get(k)) or m[k] <= 0 for k in ("num_fills", "num_closed_lots", "num_closed_positions")):
        return "No completed positions"
    if (
        m.get("portfolio_status") != "complete"
        or m.get("portfolio_reasons")
        or m.get("missing_source_sessions") != []
        or m.get("missing_equity_sessions") != []
    ):
        return "Incomplete market or portfolio history"
    if (
        m.get("portfolio_method") != METHOD
        or m.get("risk_free_rate") != 0
        or m.get("annual_sessions") != ANNUAL_SESSIONS
        or not m.get("comparison_basis")
    ):
        return "Different valuation method"
    try:
        days = us_equity_sessions(date.fromisoformat(m["period_start"]), date.fromisoformat(m["period_end"]))
    except (KeyError, ValueError, TypeError):
        return "Invalid valuation period"
    equity = m.get("equity_curve")
    if (
        len(days) < 2
        or m.get("equity_dates") != [d.isoformat() for d in days]
        or not isinstance(equity, list)
        or len(equity) != len(days)
        or any(not _finite(v) or v <= 0 for v in equity)
        or not _finite(m.get("starting_balance"))
        or m["starting_balance"] <= 0
    ):
        return "Insufficient daily portfolio values"
    if not _finite(m.get(metric)):
        return f"{RANK_METRICS[metric]} unavailable"
    return ""


def compare_runs(
    runs: list[RunSummary],
    *,
    metric: str = "total_return",
    group: str | None = None,
) -> RunComparison:
    """Select one comparable cohort. Mixed cohorts require an explicit selection."""
    if metric not in RANK_METRICS:
        raise ValueError("Unknown portfolio ranking metric")
    candidates: dict[str, list[RunSummary]] = {}
    groups: dict[str, str] = {}
    excluded: list[tuple[RunSummary, str]] = []
    for run in runs:
        if reason := _exclusion(run, metric):
            excluded.append((run, reason))
            continue
        m = run.metrics
        basis = [m[k] for k in ("period_start", "period_end", "starting_balance", "comparison_basis")]
        basis.append(m.get("comparison_evidence"))
        key = hashlib.sha256(canonical_json(basis).encode()).hexdigest()
        candidates.setdefault(key, []).append(run)
        symbols = ", ".join(m["comparison_basis"].get("universe", [])[:4])
        groups[key] = f"{m['period_start']} to {m['period_end']} · {symbols} · {key[:8]} ({len(candidates[key])})"
    if len(groups) == 1:
        group = next(iter(groups))
    elif group not in groups:
        group = None
    for key, cohort in candidates.items():
        if key != group:
            reason = "Different comparison basis" if group else "Select a comparison basis"
            excluded.extend((run, reason) for run in cohort)
    ranked = candidates.get(group, []) if group else []
    direction = 1 if metric == "max_drawdown_pct" else -1
    ranked.sort(key=lambda r: (direction * r.metrics[metric], r.id or 0))
    return RunComparison(ranked, excluded, groups, group)


def compute_trader_score(metrics: dict[str, Any]) -> float:
    """Legacy score for historical reproduction only. Disabled for current reports.

    Components (weights sum to 1.0):
        - Profit factor (30%): capped at 5.0
        - Win rate (20%): raw fraction 0-1
        - Sharpe ratio (25%): floored at -2.0
        - Max drawdown (15%): penalty relative to $50k
        - Trade count (10%): penalizes < 30 trades
    """
    if "quality_status" in metrics or not metrics.get("num_trades"):
        return 0.0
    pf = min(float(metrics.get("profit_factor", 0) or 0), 5.0)
    wr = float(metrics.get("win_rate", 0) or 0)
    dd = abs(float(metrics.get("max_drawdown", 1) or 1))
    sharpe = max(float(metrics.get("sharpe", 0) or 0), -2.0)
    n = int(metrics.get("num_trades", 0) or 0)
    trade_penalty = min(n / 30, 1.0)
    score = pf * 0.30 + wr * 0.20 + sharpe * 0.25 + (1 - min(dd / 50_000, 1)) * 0.15 + trade_penalty * 0.10
    return round(score * 100, 1)


def rank_runs(
    runs: list[Any],
) -> list[tuple[Any, float]]:
    """Legacy compatibility only. Use compare_runs for current and mixed histories."""
    if any("quality_status" in (r.metrics or {}) for r in runs):
        return [(r, r.metrics["total_return"]) for r in compare_runs(runs).ranked]
    scored = [(run, compute_trader_score(run.metrics or {})) for run in runs]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored
