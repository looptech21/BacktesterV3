"""Host paths shared by the GUI, saved configurations and the data converter."""

from __future__ import annotations

import os
from pathlib import Path

_VOLUMES = ("D:/", "/mnt/Daten/", "/mnt/d/", "/media/hp14linux/Daten/")
_PROJECT = Path(__file__).resolve().parents[2]
_DATASET = "processed_splitadjusted_OHLCV_1m5m15m1h1d"


def _data_root() -> Path:
    override = os.getenv("BACKTEST_DATA_ROOT")
    if override:
        return Path(override).expanduser().resolve()
    candidates = [Path(volume) / "Backtest_data" for volume in _VOLUMES]
    native = candidates[:1] if os.name == "nt" else candidates[1:]
    return next((path for path in native if (path / _DATASET / "bars").is_dir()), native[0])


DATA_ROOT = _data_root()
FROZEN_DATASET_ROOT = DATA_ROOT / _DATASET
SPLIT_EVENTS_FILE = DATA_ROOT / "Stock_splits_corporate_actions" / "hf_defeatbeta_stock_split_events_2026-02-16.parquet"


def host_path(path: Path | str) -> Path:
    """Translate only known project and data prefixes from saved Windows/Linux runs."""
    normalized = str(path).replace("\\", "/")
    for volume in _VOLUMES:
        if not normalized.startswith(volume):
            continue
        relative = normalized[len(volume):]
        for prefix, root in (("Backtest_data", DATA_ROOT), ("Code/BacktesterV3", _PROJECT)):
            if relative == prefix or relative.startswith(prefix + "/"):
                return root / relative[len(prefix):].lstrip("/")
    return Path(path)


def is_frozen_dataset_path(path: Path | str) -> bool:
    """Recognise prepared builds even when the user relocates or renames the root."""
    target = host_path(path)
    for location in (target, target.resolve()):
        # Keep the known name as a fail-closed guard when the manifest is missing.
        if any(Path(part) == Path(_DATASET) for part in location.parts):
            return True
        for part in (location, *location.parents):
            if part.name == "bars":
                root = part.parent
                if (root / "manifests/build_manifest.json").exists() or (root / "indicators_daily").is_dir():
                    return True
        if (location / "manifests/build_manifest.json").exists():
            return True
    return False
