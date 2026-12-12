from pathlib import Path

import pytest

from backtester import paths
from backtester.config import RunConfig
from backtester.gui.state import RunSummary, init_app_state


@pytest.mark.parametrize("volume", ["D:/", "/mnt/Daten/", "/mnt/d/", "/media/hp14linux/Daten/"])
def test_load_saved_config_for_local_host(volume, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "_PROJECT", tmp_path)
    outputs = volume + "Code/BacktesterV3/outputs"
    data = volume + "Backtest_data/"
    payload = {
        "period": {"start_date": "2024-01-01", "end_date": "2024-01-31"},
        "data": {
            "parquet_root": data + paths.FROZEN_DATASET_ROOT.name + "/bars/5m",
            "split_events_file": data + "actions/events.parquet",
            "lean_data_root": outputs + "/lean_data",
            "cache_root": outputs + "/cache",
        },
        "output": {"dir": outputs},
        "universe": {"tickers": ["AAPL"]},
    }
    config = RunConfig.model_validate(payload)
    assert config.data.parquet_root == paths.FROZEN_DATASET_ROOT / "bars/5m"
    assert config.data.split_events_file == paths.DATA_ROOT / "actions/events.parquet"
    assert config.data.lean_data_root == tmp_path / "outputs/lean_data"
    assert config.data.cache_root == tmp_path / "outputs/cache"
    assert config.output.dir == tmp_path / "outputs"
    payload["data"]["split_adjustment_mode"] = "splits_backward"
    with pytest.raises(ValueError, match="split_adjustment_mode"):
        RunConfig.model_validate(payload)


def test_windows_paths_and_custom_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKTEST_DATA_ROOT", str(tmp_path))
    assert paths._data_root() == tmp_path
    monkeypatch.setattr(paths, "DATA_ROOT", tmp_path)
    assert paths.host_path(r"D:\Backtest_data\raw\bars") == tmp_path / "raw/bars"
    assert paths.host_path("/mnt/Daten/Backtest_data_old") == Path("/mnt/Daten/Backtest_data_old")
    assert paths.host_path("storage/custom/bars") == Path("storage/custom/bars")
    assert paths.host_path("/Lean/PreparedDataset/bars/5m") == Path("/Lean/PreparedDataset/bars/5m")
    assert paths.is_frozen_dataset_path(tmp_path / paths.FROZEN_DATASET_ROOT.name / "bars/1h")
    assert not paths.is_frozen_dataset_path(tmp_path / "raw/bars/5m")


def test_saved_run_is_located_without_rewriting_history(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "_PROJECT", tmp_path)
    db = init_app_state(tmp_path / "outputs").db
    original = "/mnt/Daten/Code/BacktesterV3/outputs/example"
    run_id = db.save_run(RunSummary(None, "test", "test", "ok", original, "2026-03-03"))
    assert Path(db.get_run(run_id).run_dir) == tmp_path / "outputs/example"
    with db._connect() as connection:
        assert connection.execute("SELECT run_dir FROM runs").fetchone()[0] == original
