from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from backtester.config import RunConfig
from backtester.engine.lean_runner import (
    _dataset_mount_for_parquet_root,
    _lean_runtime_config_payload,
    docker_status,
    run_lean_docker,
)
from backtester.engine.runner import run_pipeline


def _config_with_parquet_root(tmp_path: Path, parquet_root: Path | str) -> RunConfig:
    return RunConfig.model_validate(
        {
            "run_name": "lean_mount_test",
            "period": {"start_date": "2024-01-01", "end_date": "2024-01-31"},
            "data": {
                "parquet_root": str(parquet_root),
                "lean_data_root": str(tmp_path / "lean_data"),
            },
            "universe": {"mode": "custom_list", "tickers": ["AAPL"]},
            "output": {"dir": str(tmp_path / "outputs")},
        }
    )


def test_dataset_mount_for_symbol_year_timeframe_path(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    parquet_root = tmp_path / "Backtest_data" / "processed_splitadjusted_OHLCV_1m5m15m1h1d" / "bars" / "5m"
    mount_root, container_root = _dataset_mount_for_parquet_root(parquet_root, repo_root)

    assert mount_root == tmp_path / "Backtest_data" / "processed_splitadjusted_OHLCV_1m5m15m1h1d"
    assert container_root == "/Lean/PreparedDataset/bars/5m"


def test_dataset_mount_for_relative_timeframe_path(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    parquet_root = Path("storage/smoke_dataset/bars/15m")
    mount_root, container_root = _dataset_mount_for_parquet_root(parquet_root, repo_root)

    assert mount_root == (repo_root / "storage" / "smoke_dataset")
    assert container_root == "/Lean/PreparedDataset/bars/15m"


def test_lean_runtime_payload_rewrites_parquet_root(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    dataset_root = tmp_path / "dataset"
    parquet_root = dataset_root / "bars" / "5m"
    parquet_root.mkdir(parents=True)

    config = _config_with_parquet_root(tmp_path, parquet_root)
    payload, mount_root = _lean_runtime_config_payload(config, repo_root)

    assert payload["data"]["parquet_root"] == "/Lean/PreparedDataset/bars/5m"
    assert mount_root == dataset_root
    assert str(config.data.parquet_root) == str(parquet_root)


def test_run_lean_docker_dry_run_uses_container_parquet_root(tmp_path: Path, monkeypatch) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    run_dir = tmp_path / "run"
    run_dir.mkdir()

    dataset_root = tmp_path / "dataset"
    parquet_root = dataset_root / "bars" / "5m"
    parquet_root.mkdir(parents=True)

    config = _config_with_parquet_root(tmp_path, parquet_root)

    monkeypatch.setattr("backtester.engine.lean_runner._docker_cli", lambda: None)

    result = run_lean_docker(config, run_dir, "exp_dry", repo_root, dry_run=True)

    assert result.status == "dry_run"
    assert result.lean_config_path is not None

    lean_cfg = json.loads(result.lean_config_path.read_text(encoding="utf-8"))
    cfg_payload = json.loads(lean_cfg["parameters"]["config-json"])
    assert cfg_payload["data"]["parquet_root"] == "/Lean/PreparedDataset/bars/5m"
    assert run_pipeline(config, repo_root=repo_root, dry_run=True).status == "skipped"


@pytest.mark.parametrize(("code", "os_type", "ready"), [(0, "linux", True), (0, "windows", False), (1, "", False)])
def test_docker_needs_a_running_linux_engine(monkeypatch, code, os_type, ready):
    monkeypatch.setattr("backtester.engine.lean_runner._docker_cli", lambda: "docker")
    monkeypatch.setattr(
        subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, code, os_type, "engine stopped")
    )
    ok, message = docker_status()
    assert ok is ready
    if code:
        assert "engine stopped" in message


def test_docker_mounts_frozen_dataset_read_only(tmp_path, monkeypatch):
    config = _config_with_parquet_root(tmp_path, tmp_path / "dataset/bars/5m")
    monkeypatch.setattr("backtester.engine.lean_runner.docker_status", lambda: (True, "ready"))
    monkeypatch.setattr("backtester.engine.lean_runner._docker_cli", lambda: "docker")

    def fake_run(cmd, **kwargs):
        assert f"{tmp_path / 'dataset'}:/Lean/PreparedDataset:ro" in cmd
        assert f"{tmp_path}:/Lean/Results" in cmd
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert run_lean_docker(config, tmp_path, "test", tmp_path).status == "ok"
