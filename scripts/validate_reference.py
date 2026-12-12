"""Exercise LEAN on real minute bars with intentionally permissive diagnostic thresholds."""

import argparse
from pathlib import Path

from backtester.config import RunConfig
from backtester.engine.runner import run_pipeline

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "validation"


def reference_config(case: str) -> RunConfig:
    pair = case in {"pair", "weekend", "open"}
    cb = case == "breakout"
    source = "reference_minutes_clean" if pair else "reference_minutes_rth"
    return RunConfig.model_validate(
        {
            "run_name": f"diagnostic_{case}",
            "data": {
                "parquet_root": ROOT / "outputs" / source / "bars/1m",
                "cache_root": OUTPUT / "cache" / source,
                "lean_feed_scope": "full" if pair else "rth",
            },
            "period": {
                "start_date": "2025-06-01" if pair else "2025-03-01",
                "end_date": "2025-07-20" if case in {"weekend", "open"} else "2025-07-30",
            },
            "universe": {
                "tickers": ["AAPL", "QBTS"] if pair else ["QBTS"],
                "filters": {"min_price": None, "min_avg_dollar_vol_20": None, "min_adr_pct": None},
            },
            "setups": {
                "common_breakout": {
                    "enabled": cb,
                    "min_impulse_return_pct": 0,
                    "min_3m_return_pct": None,
                    "require_orderly_lows": False,
                    "require_tightening": False,
                    "require_volume_contraction": False,
                    "require_ma_alignment": False,
                    "max_consolidation_depth_pct": 60,
                    "partial_exit_day": 1,
                },
                "episodic_pivot": {
                    "enabled": not cb,
                    "min_gap_pct": 0,
                    "min_opening_volume_ratio": 0,
                    "max_prior_runup_pct": None,
                },
            },
            "execution": {
                "risk_per_trade": 0.001,
                "max_positions": 2,
                "max_holding_days": 4,
                "force_flatten_on_end": case != "open",
            },
            "runner": {"mode": "docker"},
            "output": {"dir": OUTPUT / "runs"},
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["pivot", "breakout", "pair", "weekend", "open"])
    case = parser.parse_args().case
    config = reference_config(case)
    result = run_pipeline(config, repo_root=ROOT)
    print(result.run_dir)
    for stage in result.stages:
        print(stage.stage, stage.status, stage.error or stage.detail)
    print(result.metrics.get("quality_status"), result.metrics.get("quality_reasons"))
    if result.status != "ok" or not result.trades:
        raise SystemExit(result.error or "No closed diagnostic trade")
    if case == "open" and (not result.metrics.get("open_qty") or result.metrics.get("unrealized_net_pnl") is None):
        raise SystemExit("Expected open lots and an end-of-period valuation")
    if case == "weekend":
        import json

        fills = json.loads((result.run_dir / "lean_fills_raw.json").read_bytes())
        forced = [f for f in fills if f["exit_reason"] == "force_flatten_end"]
        if not forced or any(not f["fill_ts_utc"].startswith("2025-07-18") for f in forced):
            raise SystemExit("Missing Friday liquidation before Sunday end")
    if case == "breakout" and not result.metrics.get("num_partial_exits"):
        raise SystemExit("No partial exit in reference run")


if __name__ == "__main__":
    main()
