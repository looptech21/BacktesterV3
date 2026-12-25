"""Parameter sweep grid expansion.

Core logic from BacktesterV2's sweep_runner.py — the most elegant part of the system.
Dotted-path overrides + Cartesian product = powerful parameter variation in ~30 LOC.
"""

from __future__ import annotations

import copy
import itertools
from pathlib import Path
from typing import Any

import yaml

from backtester.config import RunConfig, SweepConfig
from backtester.experiment import experiment_id

INACTIVE_SWEEP_FIELDS = {
    "setups.common_breakout.orh_window_minutes",
    "setups.episodic_pivot.orh_window_minutes",
    "setups.episodic_pivot.max_stop_multiple_hard",
    "data.timestamp_alignment",
    "execution.long_only",
    "execution.exit_session_scope",
    "execution.order_session_scope",
}


def _check_variant(config: RunConfig, varied: set[str]) -> None:
    for path in varied:
        if path in INACTIVE_SWEEP_FIELDS or path.startswith(("output.", "runner.")):
            raise ValueError(f"Inactive sweep parameter: {path}")
        if path.startswith("setups."):
            _, strategy, field = path.split(".")
            setup = getattr(config.setups, strategy)
            if not setup.enabled and field != "enabled":
                raise ValueError(f"Disabled setup in sweep: {path}")
            if field == "premarket_gate_source_mode" and setup.ah_pm_mode != "full":
                raise ValueError(f"Inactive premarket source: {path}")
            if field in {"atr_period", "adr_period", "max_stop_multiple"} and setup.stop_cap_mode == "off":
                raise ValueError(f"Inactive stop cap: {path}")
            if field == "ma_exit_execution" and setup.ma_exit_execution != "next_open":
                raise ValueError("MOC is disabled")
            if field == "ma_alignment_tolerance_pct" and setup.ma_alignment_mode == "rising_contact":
                raise ValueError(f"Inactive rule: {path}")
            dependencies = {
                "ma_alignment_periods": "require_ma_alignment",
                "ma_alignment_tolerance_pct": "require_ma_alignment",
                "consolidation_low_tolerance_pct": "require_orderly_lows",
                "max_consolidation_volume_ratio": "require_volume_contraction",
            }
            if field in dependencies and not getattr(setup, dependencies[field]):
                raise ValueError(f"Inactive rule: {path}")


def _effective_id(config: RunConfig) -> str:
    values = config.model_dump(mode="json")
    for setup in values["setups"].values():
        if setup["stop_mode"] == "running_lod":
            setup["stop_mode"] = "running_lod_at_entry"
        setup["entry_ladder_minutes"].sort()
    ep = values["setups"]["episodic_pivot"]
    if ep["ah_pm_mode"] == "proxy":
        ep["ah_pm_mode"] = "off"
    return experiment_id(RunConfig.model_validate(values))


def set_deep(data: dict[str, Any], dotted_key: str, value: Any) -> None:
    """Set a value in a nested dict using a dotted path (e.g., 'setups.common_breakout.orh_window_minutes')."""
    parts = dotted_key.split(".")
    target = data
    for part in parts[:-1]:
        if part not in target or not isinstance(target[part], dict):
            target[part] = {}
        target = target[part]
    target[parts[-1]] = value


def grid_combinations(grid: dict[str, list[Any]]) -> list[dict[str, Any]]:
    """Expand a grid of {dotted_path: [values]} into all Cartesian product combinations."""
    if not grid:
        return [{}]
    keys = sorted(grid.keys())
    all_values = [grid[k] for k in keys]
    return [{k: v for k, v in zip(keys, vals, strict=True)} for vals in itertools.product(*all_values)]


def expand_sweep(sweep: SweepConfig, base: RunConfig) -> list[tuple[str, dict[str, Any], RunConfig]]:
    """Expand a sweep config into a list of (run_name, combo_dict, RunConfig) tuples."""
    base_dict = base.model_dump(mode="json")
    if any(not values for values in sweep.grid.values.values()):
        raise ValueError("Empty parameter selection")
    varied = {k for k, values in sweep.grid.values.items() if len(values) > 1}
    seen = set()
    combos = grid_combinations(sweep.grid.values)
    results = []

    for i, combo in enumerate(combos, start=1):
        conf = copy.deepcopy(base_dict)
        run_name = f"{sweep.run_prefix}_{i:03d}"
        conf["run_name"] = run_name

        for key, value in combo.items():
            set_deep(conf, key, value)

        run_config = RunConfig.model_validate(conf)
        _check_variant(run_config, varied)
        key = _effective_id(run_config)
        if key in seen:
            raise ValueError("Duplicate effective configuration in sweep")
        seen.add(key)
        results.append((run_name, combo, run_config))

    return results


def write_sweep_configs(
    sweep: SweepConfig,
    base: RunConfig,
    output_dir: Path,
) -> list[tuple[str, dict[str, Any], Path]]:
    """Write individual YAML configs for each sweep combination. Returns (run_name, combo, config_path) tuples."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    expanded = expand_sweep(sweep, base)
    results = []

    for run_name, combo, run_config in expanded:
        conf_path = output_dir / f"{run_name}.yaml"
        conf_dict = run_config.model_dump(mode="json")
        conf_path.write_text(yaml.safe_dump(conf_dict, sort_keys=True), encoding="utf-8")
        results.append((run_name, combo, conf_path))

    return results
