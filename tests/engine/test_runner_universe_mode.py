from __future__ import annotations

from pathlib import Path

from backtester.config import RunConfig
from backtester.engine.runner import run_pipeline


def test_run_pipeline_fails_fast_when_universe_all_resolves_zero_symbols(tmp_path: Path) -> None:
    parquet_root = tmp_path / "bars" / "5m"
    parquet_root.mkdir(parents=True, exist_ok=True)

    config = RunConfig.model_validate(
        {
            "run_name": "universe_all_empty",
            "period": {"start_date": "2024-01-01", "end_date": "2024-01-31"},
            "data": {"parquet_root": str(parquet_root)},
            "universe": {"mode": "all", "tickers": []},
            "output": {"dir": str(tmp_path / "outputs")},
        }
    )

    result = run_pipeline(config, repo_root=tmp_path, output_root=tmp_path / "outputs", dry_run=True)

    assert result.status == "error"
    assert result.stages
    assert result.stages[0].stage == "convert"
    assert result.stages[0].status == "error"
    assert result.error is not None
    assert "resolved zero symbols" in result.error
