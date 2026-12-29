"""Deterministic experiment ID computation.

Identical configs always produce the same experiment ID (SHA-256 hash).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from backtester.config import RunConfig


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, default=str, separators=(",", ":"))


def experiment_id(config: RunConfig) -> str:
    config_dump = config.model_dump(mode="json")
    # Runner and output config are infrastructure — do not affect experiment identity.
    config_dump.pop("runner", None)
    config_dump.pop("output", None)
    config_dump.pop("run_name", None)
    # Preserve existing scenario IDs when the new controls are at their legacy defaults.
    if not config.period.warmup:
        config_dump["period"].pop("warmup")
    if config.data.quality_mode == "diagnostic":
        config_dump["data"].pop("quality_mode")
    if config.data.halts_file is None:
        config_dump["data"].pop("halts_file")
    if config.data.listing_history_file is None:
        config_dump["data"].pop("listing_history_file")
    for key in ("max_position_fraction", "max_overnight_fraction", "reserve_trading_costs"):
        if not config_dump["execution"][key]:
            config_dump["execution"].pop(key)
    if config.setups.common_breakout.breakout_level_mode == "opening":
        config_dump["setups"]["common_breakout"].pop("breakout_level_mode")
    if config.setups.common_breakout.formation_profile == "legacy":
        config_dump["setups"]["common_breakout"].pop("formation_profile")
    if not config.setups.common_breakout.confirm_close:
        config_dump["setups"]["common_breakout"].pop("confirm_close")
    for settings in config_dump["setups"].values():
        for key in ("reentry_after_stop", "breakeven_after_2r"):
            if not settings[key]:
                settings.pop(key)
    if config.setups.common_breakout.partial_exit_enabled:
        config_dump["setups"]["common_breakout"].pop("partial_exit_enabled")
    if config.setups.episodic_pivot.opening_volume_basis == "daily":
        config_dump["setups"]["episodic_pivot"].pop("opening_volume_basis")
    if not config.setups.episodic_pivot.require_fresh_cross:
        config_dump["setups"]["episodic_pivot"].pop("require_fresh_cross")
    if config.setups.common_breakout.ma_alignment_mode == "minimum":
        config_dump["setups"]["common_breakout"].pop("ma_alignment_mode")
    if config.setups.episodic_pivot.opening_volume_mode == "window_end":
        config_dump["setups"]["episodic_pivot"].pop("opening_volume_mode")
    normalized = canonical_json(config_dump)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def execution_evidence(
    repo_root: Path,
    config: RunConfig,
    tickers: list[str],
    image: str | None,
    data: dict[str, Any],
    *,
    source: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Bind the starting code fingerprint to the actual resolved data and engine."""
    from backtester.engine.strategies import common_breakout, episodic_pivot

    source = source or source_fingerprint(repo_root)
    material = {
        "experiment_id": experiment_id(config),
        **source,
        "data_sha256": hashlib.sha256(canonical_json(data).encode()).hexdigest(),
        "image": image,
        "algorithm": config.runner.algorithm_file,
        "tickers": tickers,
        "rules": {
            name: module.rule_version(getattr(config.setups, name))
            for name, module in (("common_breakout", common_breakout), ("episodic_pivot", episodic_pivot))
            if getattr(config.setups, name).enabled
        },
    }
    material["execution_id"] = hashlib.sha256(canonical_json(material).encode()).hexdigest()
    return material


def source_fingerprint(repo_root: Path) -> dict[str, Any]:
    """Include edits invisible to the Git revision."""
    root = repo_root.resolve()
    code = hashlib.sha256()
    for path in sorted((root / "src" / "backtester").rglob("*.py")):
        code.update(path.relative_to(root).as_posix().encode())
        code.update(hashlib.sha256(path.read_bytes()).digest())
    try:
        git = ["git", "-c", f"safe.directory={root.as_posix()}", "-C", str(root)]
        revision = subprocess.check_output(
            [*git, "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=5,
            text=True,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        revision = None
    return {"revision": revision, "source_sha256": code.hexdigest()}
