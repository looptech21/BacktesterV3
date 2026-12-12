"""GUI service: RunConfig defaults, validation, and persistence."""

from __future__ import annotations

import hashlib
import json
from calendar import monthrange
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from backtester.config import RunConfig
from backtester.experiment import experiment_id
from backtester.gui.state import AppState
from backtester.paths import FROZEN_DATASET_ROOT

DATASET_PARQUET_BASE = FROZEN_DATASET_ROOT / "bars"
DEFAULT_PARQUET_ROOT = DATASET_PARQUET_BASE / "5m"
DEFAULT_PERIOD_START = date(2018, 1, 1)
DEFAULT_PERIOD_END = date(2025, 12, 31)
TIMEFRAME_ORDER = {"1m": 0, "5m": 1, "15m": 2, "1h": 3, "1d": 4}
MONTH_CACHE_DIRNAME = "month_index_cache"
NY_TZ = "America/New_York"


class ConfigService:
    def __init__(self, state: AppState) -> None:
        self.state = state
        self._month_cache_mem: dict[str, tuple[dict[str, int], list[str]]] = {}

    def available_parquet_roots(self) -> list[Path]:
        roots: list[Path] = []
        if DATASET_PARQUET_BASE.exists():
            for timeframe_dir in sorted(DATASET_PARQUET_BASE.iterdir()):
                if not timeframe_dir.is_dir():
                    continue
                if timeframe_dir.name not in TIMEFRAME_ORDER:
                    continue
                if next(timeframe_dir.glob("symbol=*/year=*.parquet"), None) is not None:
                    roots.append(timeframe_dir.resolve())
        if DEFAULT_PARQUET_ROOT.exists() and DEFAULT_PARQUET_ROOT.resolve() not in roots:
            roots.append(DEFAULT_PARQUET_ROOT.resolve())
        return sorted(roots, key=self._root_sort_key)

    def parquet_root_options(self) -> dict[str, str]:
        options: dict[str, str] = {}
        for root in self.available_parquet_roots():
            options[str(root)] = self._label_for_parquet_root(root)
        return options

    def detect_period_for_parquet_root(self, parquet_root: Path) -> tuple[date, date] | None:
        root = Path(parquet_root)
        if not root.exists() or not root.is_dir():
            return None

        from_manifests = self._detect_period_from_manifests(root)
        if from_manifests is not None:
            return from_manifests

        years: set[int] = set()
        for path in root.glob("symbol=*/year=*.parquet"):
            try:
                year = int(path.stem.split("=", 1)[1])
            except Exception:
                continue
            years.add(year)

        if not years:
            return None

        return date(min(years), 1, 1), date(max(years), 12, 31)

    def build_default_config(self) -> RunConfig:
        roots = self.available_parquet_roots()
        if DEFAULT_PARQUET_ROOT.exists():
            parquet_root = DEFAULT_PARQUET_ROOT.resolve()
        elif roots:
            parquet_root = roots[0]
        else:
            parquet_root = Path("parquet_data")

        available_period = self.detect_period_for_parquet_root(parquet_root)
        if available_period is None:
            start_date, end_date = DEFAULT_PERIOD_START, DEFAULT_PERIOD_END
        else:
            start_date, end_date = available_period

        base = {
            "run_name": "baseline",
            "period": {"start_date": start_date, "end_date": end_date},
            "data": {
                "parquet_root": parquet_root,
                "lean_data_root": self.lean_data_root_for_parquet_root(parquet_root),
                "cache_root": self.state.output_root / "cache",
                "timezone": "America/New_York",
                "rth_start": "09:30",
                "rth_end": "16:00",
                "source_layout": "symbol_year",
                "lean_feed_scope": "full",
                "split_adjustment_mode": "none",
            },
            "universe": {
                "mode": "custom_list",
                "tickers": ["AAPL", "TSLA", "NVDA"],
                "filters": {"exclude_otc": True},
            },
            "execution": {
                "order_session_scope": "rth_only",
                "exit_session_scope": "rth_only",
            },
            "output": {"dir": self.state.output_root},
        }
        step = {"5m": 5, "15m": 15, "1h": 60}.get(parquet_root.name, 1)
        if step > 1:
            windows = sorted({step, 60})
            base["setups"] = {
                "common_breakout": {"entry_ladder_minutes": windows},
                "episodic_pivot": {
                    "entry_ladder_minutes": windows,
                    "opening_volume_window_minutes": ((20 + step - 1) // step) * step,
                },
            }
        return RunConfig.model_validate(base)

    def config_to_yaml(self, config: RunConfig) -> str:
        data = config.model_dump(mode="json")
        return yaml.safe_dump(data, sort_keys=False)

    def yaml_to_config(self, raw: str) -> RunConfig:
        data = yaml.safe_load(raw) or {}
        if not isinstance(data, dict):
            raise ValueError("YAML must parse to a mapping at the top level")
        return RunConfig.model_validate(data)

    def save_named_config(self, name: str, config: RunConfig) -> int:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Config name must not be empty")
        exp_id = experiment_id(config)
        yaml_text = self.config_to_yaml(config)
        return self.state.db.save_config(clean_name, exp_id, yaml_text)

    def list_saved_configs(self) -> list[dict[str, Any]]:
        return self.state.db.list_configs()

    def load_saved_config(self, config_id: int) -> RunConfig:
        raw = self.state.db.get_config_yaml(config_id)
        if raw is None:
            raise ValueError(f"No saved config with id={config_id}")
        return self.yaml_to_config(raw)

    def lean_data_root_for_parquet_root(self, parquet_root: Path) -> Path:
        _, timeframe = self.session_timeframe_from_path(Path(parquet_root))
        return self.state.output_root / "lean_data" / f"timeframe_{timeframe}"

    def available_months_for_parquet_root(self, parquet_root: Path) -> list[str]:
        root = Path(parquet_root)
        if not root.exists() or not root.is_dir():
            return []

        root_key = str(root.resolve())
        cache_path = self._month_cache_file(root)

        # Fast path for frozen dataset roots with manifests.
        # Avoid expensive full-file fingerprinting/parquet scanning at GUI startup.
        manifest_period = self._detect_period_from_manifests(root)
        if manifest_period is not None:
            manifest_fp = {
                "manifest_start_ordinal": manifest_period[0].toordinal(),
                "manifest_end_ordinal": manifest_period[1].toordinal(),
            }
            cached = self._month_cache_mem.get(root_key)
            if cached is not None and cached[0] == manifest_fp:
                return list(cached[1])

            if cache_path.exists():
                try:
                    payload = json.loads(cache_path.read_text(encoding="utf-8"))
                    cached_fp = payload.get("fingerprint")
                    months = payload.get("months")
                    if cached_fp == manifest_fp and isinstance(months, list):
                        clean_months = sorted({str(m) for m in months if self._is_yyyy_mm(str(m))})
                        self._month_cache_mem[root_key] = (manifest_fp, clean_months)
                        return list(clean_months)
                except Exception:
                    pass

            months = self.expand_month_range(manifest_period[0], manifest_period[1])
            self._month_cache_mem[root_key] = (manifest_fp, months)
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(
                    json.dumps(
                        {
                            "parquet_root": root_key,
                            "fingerprint": manifest_fp,
                            "months": months,
                        },
                        indent=2,
                        sort_keys=True,
                    ),
                    encoding="utf-8",
                )
            except Exception:
                pass
            return list(months)

        files = sorted(root.glob("symbol=*/year=*.parquet"))
        if not files:
            return []

        fingerprint = self._month_index_fingerprint(files)
        cached = self._month_cache_mem.get(root_key)
        if cached is not None and cached[0] == fingerprint:
            return list(cached[1])

        if cache_path.exists():
            try:
                payload = json.loads(cache_path.read_text(encoding="utf-8"))
                cached_fp = payload.get("fingerprint")
                months = payload.get("months")
                if cached_fp == fingerprint and isinstance(months, list):
                    clean_months = sorted({str(m) for m in months if self._is_yyyy_mm(str(m))})
                    self._month_cache_mem[root_key] = (fingerprint, clean_months)
                    return list(clean_months)
            except Exception:
                pass

        months = self._compute_available_months(root, files)
        self._month_cache_mem[root_key] = (fingerprint, months)
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps(
                    {
                        "parquet_root": root_key,
                        "fingerprint": fingerprint,
                        "months": months,
                    },
                    indent=2,
                    sort_keys=True,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass
        return list(months)

    def _detect_period_from_manifests(self, parquet_root: Path) -> tuple[date, date] | None:
        dataset_root = self._dataset_root_from_parquet_root(parquet_root)
        if dataset_root is None:
            return None

        # A symbol can be eligible for a year even when the build ends mid-year.
        horizon = None
        build_manifest_path = dataset_root / "manifests" / "build_manifest.json"
        if build_manifest_path.exists():
            try:
                build = json.loads(build_manifest_path.read_text(encoding="utf-8"))
                horizon = date.fromisoformat(str(build.get("split_horizon_end_date") or ""))
            except (OSError, ValueError, AttributeError):
                pass

        eligibility_path = dataset_root / "manifests" / "universe" / "eligibility_summary.json"
        if eligibility_path.exists():
            try:
                payload = json.loads(eligibility_path.read_text(encoding="utf-8"))
                start_text = str(payload.get("start_date") or "")
                per_year = payload.get("per_year") or []
                years = []
                for row in per_year:
                    if isinstance(row, dict) and "year" in row:
                        years.append(int(row["year"]))
                if start_text and years:
                    start_day = date.fromisoformat(start_text)
                    end_day = date(max(years), 12, 31)
                    if horizon:
                        end_day = min(end_day, horizon)
                    if end_day >= start_day:
                        return start_day, end_day
            except Exception:
                pass

        if horizon and horizon >= DEFAULT_PERIOD_START:
            return DEFAULT_PERIOD_START, horizon

        return None

    @staticmethod
    def _dataset_root_from_parquet_root(parquet_root: Path) -> Path | None:
        root = Path(parquet_root)
        if root.name in TIMEFRAME_ORDER and root.parent.name == "bars":
            return root.parent.parent
        if root.name == "bars":
            return root.parent
        return None

    @staticmethod
    def expand_month_range(start_day: date, end_day: date) -> list[str]:
        if end_day < start_day:
            return []
        year = start_day.year
        month = start_day.month
        out: list[str] = []
        while (year, month) <= (end_day.year, end_day.month):
            out.append(f"{year:04d}-{month:02d}")
            month += 1
            if month > 12:
                month = 1
                year += 1
        return out

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _root_sort_key(path: Path) -> tuple[int, str]:
        timeframe = path.name if path.name in TIMEFRAME_ORDER else "unknown"
        return TIMEFRAME_ORDER.get(timeframe, 99), str(path)

    @staticmethod
    def _label_for_parquet_root(path: Path) -> str:
        _, timeframe = ConfigService.session_timeframe_from_path(path)
        return f"full / {timeframe}"

    @staticmethod
    def session_timeframe_from_path(path: Path) -> tuple[str, str]:
        # Strict new layout only: .../bars/<timeframe>
        if path.name in TIMEFRAME_ORDER:
            return "full", path.name
        return "full", "custom"

    @staticmethod
    def month_start_end(month_text: str) -> tuple[date, date]:
        year, month = month_text.split("-", 1)
        year_i = int(year)
        month_i = int(month)
        start_day = date(year_i, month_i, 1)
        end_day = date(year_i, month_i, monthrange(year_i, month_i)[1])
        return start_day, end_day

    @staticmethod
    def _is_yyyy_mm(text: str) -> bool:
        parts = text.split("-", 1)
        if len(parts) != 2:
            return False
        year, month = parts
        return len(year) == 4 and len(month) == 2 and year.isdigit() and month.isdigit()

    def _month_index_fingerprint(self, files: list[Path]) -> dict[str, int]:
        max_mtime_ns = 0
        total_size = 0
        for path in files:
            try:
                stat = path.stat()
            except Exception:
                continue
            total_size += int(stat.st_size)
            max_mtime_ns = max(max_mtime_ns, int(stat.st_mtime_ns))
        return {
            "file_count": len(files),
            "total_size": total_size,
            "max_mtime_ns": max_mtime_ns,
        }

    def _month_cache_file(self, parquet_root: Path) -> Path:
        key = hashlib.sha1(str(parquet_root.resolve()).encode("utf-8")).hexdigest()[:16]
        return self.state.output_root / "cache" / MONTH_CACHE_DIRNAME / f"{key}.json"

    def _compute_available_months(self, parquet_root: Path, files: list[Path]) -> list[str]:
        months: set[str] = set()
        manifest_period = self._detect_period_from_manifests(parquet_root)
        target_months = (
            set(self.expand_month_range(manifest_period[0], manifest_period[1]))
            if manifest_period is not None
            else None
        )

        for file_path in files:
            months.update(self._months_from_file(file_path))
            if target_months and target_months.issubset(months):
                break
        return sorted(months)

    @staticmethod
    def _months_from_file(file_path: Path) -> set[str]:
        for column in ("session_date", "ts_utc", "timestamp"):
            try:
                frame = pd.read_parquet(file_path, columns=[column])
            except Exception:
                continue
            if column not in frame.columns:
                continue
            series = pd.to_datetime(frame[column], errors="coerce", utc=column in {"ts_utc", "timestamp"})
            if series.isna().all():
                continue
            if column in {"ts_utc", "timestamp"}:
                series = series.dt.tz_convert(NY_TZ)
            month_values = series.dt.strftime("%Y-%m").dropna()
            if month_values.empty:
                continue
            return {str(v) for v in month_values.tolist() if isinstance(v, str)}
        return set()
