"""Unified configuration models for BacktesterV3.

All config is defined as Pydantic models. Loaded from YAML, validated on construction.
No config value is ever hardcoded in the engine — everything flows through here.

Parameter ownership:
- data.*       → WHERE to find OHLCV data
- universe.*   → WHICH tickers to test
- setups.*     → SCAN: what signals to generate (per-strategy params)
- execution.*  → SIMULATION: how to trade those signals (shared across strategies)
- runner.*     → INFRASTRUCTURE: how LEAN runs (hidden from casual users)
- output.*     → WHERE to write results
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from backtester.engine.strategies.formation import FormationProfile
from backtester.paths import FROZEN_DATASET_ROOT, SPLIT_EVENTS_FILE, host_path, is_frozen_dataset_path

_FROZEN = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
HostPath = Annotated[Path, AfterValidator(host_path)]


def discover_symbol_year_tickers(
    parquet_root: Path | str,
    *,
    start_year: int | None = None,
    end_year: int | None = None,
) -> list[str]:
    root = Path(parquet_root)
    if not root.exists() or not root.is_dir():
        return []

    out: set[str] = set()
    for path in root.glob("symbol=*/year=*.parquet"):
        try:
            year = int(path.stem.split("=", 1)[1])
        except Exception:
            continue
        if start_year is not None and year < start_year:
            continue
        if end_year is not None and year > end_year:
            continue

        parent = path.parent.name
        if not parent.startswith("symbol="):
            continue
        symbol = parent.split("=", 1)[1].strip().upper()
        if symbol:
            out.add(symbol)

    return sorted(out)


# ---------------------------------------------------------------------------
# Data config
# ---------------------------------------------------------------------------


class DataConfig(BaseModel):
    model_config = _FROZEN

    parquet_root: HostPath
    lean_data_root: HostPath = Path("outputs/lean_data")
    cache_root: HostPath = Path("outputs/cache")
    timezone: str = "America/New_York"
    rth_start: str = "09:30"
    rth_end: str = "16:00"
    timestamp_alignment: Literal["auto", "utc", "eastern"] = "auto"
    source_layout: Literal["symbol_year"] = "symbol_year"
    lean_feed_scope: Literal["full", "rth"] = "full"
    split_adjustment_mode: Literal["none", "splits_backward"] = "none"
    split_events_file: HostPath = SPLIT_EVENTS_FILE
    split_adjust_volume: bool = True
    quality_mode: Literal["diagnostic", "acceptance"] = "diagnostic"
    halts_file: HostPath | None = None
    listing_history_file: HostPath | None = None


# ---------------------------------------------------------------------------
# Universe config
# ---------------------------------------------------------------------------


class UniverseFiltersConfig(BaseModel):
    model_config = _FROZEN

    min_price: float | None = 5.0
    max_price: float | None = None
    min_avg_dollar_vol_20: float | None = 1_000_000.0
    min_adr_pct: float | None = 3.0
    exclude_otc: bool = True

    @field_validator("min_price", "max_price", "min_avg_dollar_vol_20", "min_adr_pct")
    @classmethod
    def validate_non_negative(cls, value: float | None) -> float | None:
        if value is not None and value < 0:
            raise ValueError("must be >= 0")
        return value

    @model_validator(mode="after")
    def validate_min_max(self) -> UniverseFiltersConfig:
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("min_price must be <= max_price")
        return self


class UniverseConfig(BaseModel):
    model_config = _FROZEN

    mode: Literal["custom_list", "all"] = "custom_list"
    tickers: list[str] = Field(default_factory=list)
    tickers_csv: HostPath | None = None
    filters: UniverseFiltersConfig = Field(default_factory=UniverseFiltersConfig)

    @field_validator("tickers")
    @classmethod
    def normalize_tickers(cls, value: list[str]) -> list[str]:
        cleaned = {t.strip().upper() for t in value if t and t.strip()}
        return sorted(cleaned)


# ---------------------------------------------------------------------------
# Period config
# ---------------------------------------------------------------------------


class PeriodConfig(BaseModel):
    model_config = _FROZEN

    start_date: date
    end_date: date
    warmup: bool = False

    @model_validator(mode="after")
    def validate_range(self) -> PeriodConfig:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be >= start_date")
        return self


# ---------------------------------------------------------------------------
# Strategy setup configs (per-strategy parameters)
# ---------------------------------------------------------------------------


class CommonBreakoutConfig(BaseModel):
    model_config = _FROZEN

    enabled: bool = True
    allow_scale_in: bool = False
    impulse_lookback_days: int = Field(default=63, ge=1)
    min_impulse_return_pct: float = 50.0
    min_3m_return_pct: float | None = 40.0
    consolidation_min_days: int = Field(default=10, ge=1)
    consolidation_max_days: int = Field(default=40, ge=1)
    max_consolidation_depth_pct: float = 25.0
    require_orderly_lows: bool = True
    consolidation_low_tolerance_pct: float = 2.0
    require_tightening: bool = True
    require_ma_alignment: bool = True
    ma_alignment_mode: Literal["minimum", "rising_contact"] = "minimum"
    ma_alignment_periods: list[int] = Field(default_factory=lambda: [20, 50])
    ma_alignment_tolerance_pct: float = 3.0
    require_volume_contraction: bool = True
    max_consolidation_volume_ratio: float = 0.7
    breakout_level_mode: Literal["opening", "base", "high_20"] = "opening"
    formation_profile: FormationProfile = "legacy"
    confirm_close: bool = False
    reentry_after_stop: bool = False
    breakeven_after_2r: bool = False
    partial_exit_enabled: bool = True
    orh_window_minutes: int = 5
    entry_ladder_minutes: list[int] = Field(default_factory=lambda: [1, 5, 60])
    stop_mode: Literal["running_lod", "running_lod_at_entry", "dminus1_open", "dminus1_low"] = "running_lod"
    stop_cap_mode: Literal["hard", "warn", "off"] = "hard"
    atr_period: int = Field(default=14, ge=1)
    adr_period: int = Field(default=21, ge=1)
    max_stop_multiple: float = Field(default=1.0, gt=0)
    partial_exit_day: int = Field(default=3, ge=1)
    partial_exit_fraction: float = Field(default=0.3333, gt=0, lt=1)
    partial_exit_time: Literal["any_bar", "open", "close_window"] = "any_bar"
    move_stop_to_be_after_partial: bool = True
    trailing_ma_days: int = Field(default=10, ge=2)
    ma_exit_execution: Literal["next_open", "moc"] = "next_open"

    @model_validator(mode="after")
    def validate_consolidation(self) -> CommonBreakoutConfig:
        if self.consolidation_min_days > self.consolidation_max_days:
            raise ValueError("Consolidation minimum cannot exceed maximum")
        if not self.ma_alignment_periods or min(self.ma_alignment_periods) < 1:
            raise ValueError("MA periods must be positive")
        if self.ma_alignment_mode == "rising_contact" and not self.require_ma_alignment:
            raise ValueError("Rising contact requires MA alignment")
        if self.formation_profile != "legacy":
            if self.formation_profile != "wp9" and self.breakout_level_mode != "high_20":
                raise ValueError("WP14 filter comparisons require high_20")
            if self.entry_ladder_minutes != [5] or self.reentry_after_stop:
                raise ValueError("WP14 requires the [5] entry ladder and no re-entry")
            if self.confirm_close and self.formation_profile != "control":
                raise ValueError("WP14 uses high confirmation. WP17 permits close confirmation only on control.")
            if self.ma_alignment_mode != "rising_contact" or self.ma_alignment_periods != [10, 20]:
                raise ValueError("WP14 requires rising_contact with SMA periods [10, 20]")
            # Fixed comparisons must not silently ignore edited formation parameters.
            for name in (
                "impulse_lookback_days", "min_impulse_return_pct", "min_3m_return_pct", "consolidation_min_days",
                "consolidation_max_days", "max_consolidation_depth_pct", "require_orderly_lows",
                "consolidation_low_tolerance_pct", "require_tightening", "require_volume_contraction",
                "max_consolidation_volume_ratio", "ma_alignment_tolerance_pct",
            ):
                if getattr(self, name) != type(self).model_fields[name].default:
                    raise ValueError(f"WP14 uses the fixed WP9 setting for {name}")
        return self

    @field_validator("entry_ladder_minutes")
    @classmethod
    def validate_entry_ladder(cls, value: list[int]) -> list[int]:
        ordered: list[int] = []
        for item in value:
            minute = int(item)
            if not 0 < minute < 390:
                raise ValueError("Entry windows must be shorter than a regular session")
            if minute not in ordered:
                ordered.append(minute)
        if not ordered:
            raise ValueError("entry_ladder_minutes must not be empty")
        return ordered


class EpisodicPivotConfig(BaseModel):
    model_config = _FROZEN

    enabled: bool = True
    min_gap_pct: float = 10.0
    min_opening_volume_ratio: float = Field(default=3.0, ge=0)
    opening_volume_window_minutes: int = Field(default=20, gt=0, lt=390)
    opening_volume_mode: Literal["window_end", "by_deadline"] = "window_end"
    opening_volume_basis: Literal["daily", "same_window"] = "daily"
    require_fresh_cross: bool = False
    reentry_after_stop: bool = False
    breakeven_after_2r: bool = False
    ah_pm_mode: Literal["off", "proxy", "full"] = "off"
    premarket_gate_source_mode: Literal["precomputed_preferred", "require_precomputed", "proxy_only"] = (
        "precomputed_preferred"
    )
    orh_window_minutes: int = 5
    entry_ladder_minutes: list[int] = Field(default_factory=lambda: [1, 5, 60])
    stop_mode: Literal["running_lod", "running_lod_at_entry", "dminus1_open", "dminus1_low"] = "running_lod"
    stop_cap_mode: Literal["hard", "warn", "off"] = "hard"
    atr_period: int = Field(default=14, ge=1)
    adr_period: int = Field(default=21, ge=1)
    max_stop_multiple: float = Field(default=1.0, gt=0)
    max_stop_multiple_hard: float = 1.5
    max_prior_runup_pct: float | None = 100.0
    trailing_ma_days: int = Field(default=20, ge=2)
    trailing_switch_mode: Literal["ma_above_initial_stop"] = "ma_above_initial_stop"
    ma_exit_execution: Literal["next_open", "moc"] = "next_open"
    allow_scale_in: bool = False

    @field_validator("entry_ladder_minutes")
    @classmethod
    def validate_entry_ladder(cls, value: list[int]) -> list[int]:
        ordered: list[int] = []
        for item in value:
            minute = int(item)
            if not 0 < minute < 390:
                raise ValueError("Entry windows must be shorter than a regular session")
            if minute not in ordered:
                ordered.append(minute)
        if not ordered:
            raise ValueError("entry_ladder_minutes must not be empty")
        return ordered

    @field_validator("max_prior_runup_pct")
    @classmethod
    def validate_max_prior_runup_pct(cls, value: float | None) -> float | None:
        if value is not None and value <= 0:
            raise ValueError("max_prior_runup_pct must be > 0 when set")
        return value

    @model_validator(mode="after")
    def validate_stop_multiples(self) -> EpisodicPivotConfig:
        if self.opening_volume_basis == "same_window" and (
            self.opening_volume_mode != "window_end" or self.ah_pm_mode == "full"
        ):
            raise ValueError("Same-window volume requires a completed regular opening window")
        if self.opening_volume_mode == "by_deadline" and self.ah_pm_mode == "full":
            raise ValueError("The opening volume deadline requires regular-session activation")
        if self.max_stop_multiple_hard < self.max_stop_multiple:
            raise ValueError("max_stop_multiple_hard must be >= max_stop_multiple")
        return self


class SetupsConfig(BaseModel):
    model_config = _FROZEN

    common_breakout: CommonBreakoutConfig = Field(default_factory=CommonBreakoutConfig)
    episodic_pivot: EpisodicPivotConfig = Field(default_factory=EpisodicPivotConfig)

    @model_validator(mode="after")
    def at_least_one_enabled(self) -> SetupsConfig:
        if not self.common_breakout.enabled and not self.episodic_pivot.enabled:
            raise ValueError("At least one setup must be enabled")
        return self


# ---------------------------------------------------------------------------
# Execution config (shared across strategies)
# ---------------------------------------------------------------------------


class ExecutionConfig(BaseModel):
    model_config = _FROZEN

    initial_cash: float = Field(default=100_000.0, gt=0)
    max_positions: int = Field(default=10, ge=1)
    risk_per_trade: float = 0.01
    max_position_fraction: float | None = Field(default=None, gt=0, le=1)
    max_overnight_fraction: float | None = Field(default=None, gt=0, le=1)
    reserve_trading_costs: bool = False
    commission_per_share: float = Field(default=0.005, ge=0)
    min_commission: float = Field(default=1.0, ge=0)
    slippage_bps: float = Field(default=5.0, ge=0, lt=10_000)
    leakage_guard: Literal["strict_t_plus_1"] = "strict_t_plus_1"
    order_session_scope: Literal["rth_only", "full"] = "rth_only"
    exit_session_scope: Literal["rth_only", "full"] = "rth_only"
    entry_margin_buffer_pct: float = 0.02
    max_order_error_rate: float = 0.01
    long_only: bool = True
    force_flatten_on_end: bool = True
    allow_overnight: bool = True
    max_holding_days: int | None = Field(default=None, ge=1)

    @field_validator("risk_per_trade", "entry_margin_buffer_pct", "max_order_error_rate")
    @classmethod
    def validate_rate_range(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("must be in [0.0, 1.0]")
        return value


# ---------------------------------------------------------------------------
# Runner config (LEAN infrastructure — hidden from casual users)
# ---------------------------------------------------------------------------


class RunnerConfig(BaseModel):
    model_config = _FROZEN

    mode: Literal["auto", "docker", "dotnet"] = "auto"
    docker_image: str = "quantconnect/lean@sha256:2182941ca094ef61d843d2eecc997660eb99d2b3af0cf645d2ca20e62abb76f0"
    lean_repo_path: Path | None = None
    algorithm_file: str = "algorithm/QM_MVP.py"
    auto_convert_data: bool = True
    validate_lean_data: bool = False


# ---------------------------------------------------------------------------
# Output config
# ---------------------------------------------------------------------------


class OutputConfig(BaseModel):
    model_config = _FROZEN

    dir: HostPath = Path("outputs")
    generate_charts: bool = True
    generate_html_report: bool = True


# ---------------------------------------------------------------------------
# Top-level RunConfig
# ---------------------------------------------------------------------------


class RunConfig(BaseModel):
    model_config = _FROZEN

    schema_version: str = "1.0.0"
    run_name: str = "backtest_run"

    data: DataConfig
    universe: UniverseConfig
    period: PeriodConfig
    setups: SetupsConfig = Field(default_factory=SetupsConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)
    runner: RunnerConfig = Field(default_factory=RunnerConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)

    @property
    def use_warmup(self) -> bool:
        return self.period.warmup or self.data.quality_mode == "acceptance"

    @model_validator(mode="after")
    def validate_split_mode_for_frozen_dataset(self) -> RunConfig:
        if is_frozen_dataset_path(self.data.parquet_root) and self.data.split_adjustment_mode != "none":
            raise ValueError(
                "data.split_adjustment_mode must be 'none' for the frozen split-adjusted dataset root "
                f"({FROZEN_DATASET_ROOT})."
            )
        return self

    def resolved_tickers(self, config_dir: Path | None = None) -> list[str]:
        tickers = list(self.universe.tickers)
        if self.universe.tickers_csv:
            csv_path = self.universe.tickers_csv
            if not csv_path.is_absolute() and config_dir:
                csv_path = (config_dir / csv_path).resolve()
            text = csv_path.read_text(encoding="utf-8")
            for raw in text.replace("\n", ",").split(","):
                if raw.strip():
                    tickers.append(raw.strip())
        if self.universe.mode == "all":
            tickers.extend(
                discover_symbol_year_tickers(
                    self.data.parquet_root,
                    start_year=self.period.start_date.year,
                    end_year=self.period.end_date.year,
                )
            )
        return sorted({t.upper() for t in tickers if t})


# ---------------------------------------------------------------------------
# Sweep config
# ---------------------------------------------------------------------------


class SweepGridConfig(BaseModel):
    model_config = _FROZEN

    values: dict[str, list[Any]] = Field(default_factory=dict)


class SweepConfig(BaseModel):
    model_config = _FROZEN

    schema_version: str = "1.0.0"
    base_config: Path
    run_prefix: str = "sweep"
    serial: bool = True
    grid: SweepGridConfig


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_run_config(path: Path) -> RunConfig:
    raw = load_yaml(path)
    return RunConfig.model_validate(raw)


def load_sweep_config(path: Path) -> SweepConfig:
    raw = load_yaml(path)
    return SweepConfig.model_validate(raw)
