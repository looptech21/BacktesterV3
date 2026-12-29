"""Shared scenario model helpers for merged design and sweep UX."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import UnionType
from typing import Annotated, Any, Literal, Union, get_args, get_origin

from pydantic import BaseModel

from backtester.config import RunConfig
from backtester.paths import host_path
from backtester.sweep.grid import INACTIVE_SWEEP_FIELDS

MAX_COMBOS = 200
WARN_COMBOS = 50
DEFAULT_NAME_TEMPLATE = "scenario_{index03}"
_ALLOWED_NAME_TOKENS = {"index", "index03"}


@dataclass(frozen=True)
class ScenarioFieldSpec:
    path: str
    section: Literal[
        "Data",
        "Universe",
        "Period",
        "Common Breakout",
        "Episodic Pivot",
        "Execution",
        "Runner",
        "Output",
    ]
    kind: Literal[
        "int",
        "float",
        "bool",
        "enum",
        "str",
        "path",
        "date",
        "int_list",
        "str_list",
        "optional_int",
        "optional_float",
        "optional_path",
    ]
    allowed_values: list[Any] | None
    sweep_enabled: bool
    lock_only: bool
    label: str
    help_text: str


@dataclass
class SweepRowState:
    mode: Literal["off", "lock", "sweep"] = "off"
    lock_value: Any | None = None
    sweep_values: list[Any] | None = None

    def __post_init__(self) -> None:
        if self.sweep_values is None:
            self.sweep_values = []


@dataclass
class GeneratedSweepBatch:
    base_config_fingerprint: str
    name_template: str
    grid_values: dict[str, list[Any]]
    expanded: list[tuple[str, dict[str, Any], RunConfig]]
    preview_rows: list[dict[str, Any]]
    combo_count: int
    is_stale: bool = False


SECTION_ORDER: list[
    Literal[
        "Data",
        "Universe",
        "Period",
        "Common Breakout",
        "Episodic Pivot",
        "Execution",
        "Runner",
        "Output",
    ]
] = [
    "Data",
    "Universe",
    "Period",
    "Common Breakout",
    "Episodic Pivot",
    "Execution",
    "Runner",
    "Output",
]


_SWEEP_PATHS = (
    "setups.common_breakout.",
    "setups.episodic_pivot.",
    "execution.",
)


# Static curated values for all sweep-capable fields (setups.* + execution.*)
CURATED_SWEEP_VALUES: dict[str, list[Any]] = {
    "setups.common_breakout.enabled": [True, False],
    "setups.common_breakout.impulse_lookback_days": [21, 42, 63, 84, 126],
    "setups.common_breakout.min_impulse_return_pct": [25.0, 40.0, 50.0, 75.0, 100.0],
    "setups.common_breakout.min_3m_return_pct": [None, 20.0, 30.0, 40.0, 50.0],
    "setups.common_breakout.consolidation_min_days": [5, 10, 15, 20],
    "setups.common_breakout.consolidation_max_days": [20, 30, 40, 50, 60],
    "setups.common_breakout.max_consolidation_depth_pct": [10.0, 15.0, 25.0, 35.0],
    "setups.common_breakout.require_orderly_lows": [True, False],
    "setups.common_breakout.consolidation_low_tolerance_pct": [1.0, 2.0, 3.0, 5.0],
    "setups.common_breakout.require_tightening": [True, False],
    "setups.common_breakout.require_ma_alignment": [True, False],
    "setups.common_breakout.ma_alignment_mode": ["minimum", "rising_contact"],
    "setups.common_breakout.breakout_level_mode": ["opening", "base", "high_20"],
    "setups.common_breakout.confirm_close": [False, True],
    "setups.common_breakout.reentry_after_stop": [False, True],
    "setups.common_breakout.breakeven_after_2r": [False, True],
    "setups.common_breakout.partial_exit_enabled": [True, False],
    "setups.common_breakout.ma_alignment_periods": [[10, 20], [20, 50], [20, 50, 100]],
    "setups.common_breakout.ma_alignment_tolerance_pct": [1.0, 2.0, 3.0, 5.0],
    "setups.common_breakout.require_volume_contraction": [True, False],
    "setups.common_breakout.max_consolidation_volume_ratio": [0.5, 0.7, 0.9, 1.1],
    "setups.common_breakout.orh_window_minutes": [5, 15, 30, 60],
    "setups.common_breakout.entry_ladder_minutes": [[1, 5, 60], [1, 5, 30], [1, 3, 5], [1, 15, 60], [5]],
    "setups.common_breakout.stop_mode": ["running_lod", "running_lod_at_entry", "dminus1_open", "dminus1_low"],
    "setups.common_breakout.stop_cap_mode": ["hard", "warn", "off"],
    "setups.common_breakout.atr_period": [10, 14, 21, 30],
    "setups.common_breakout.adr_period": [14, 21, 30, 42],
    "setups.common_breakout.max_stop_multiple": [0.5, 0.75, 1.0, 1.25, 1.5],
    "setups.common_breakout.partial_exit_day": [1, 2, 3, 4, 5],
    "setups.common_breakout.partial_exit_fraction": [0.25, 0.3333, 0.5, 0.66],
    "setups.common_breakout.partial_exit_time": ["any_bar", "open", "close_window"],
    "setups.common_breakout.move_stop_to_be_after_partial": [True, False],
    "setups.common_breakout.trailing_ma_days": [10, 20, 50, 100, 200],
    "setups.common_breakout.ma_exit_execution": ["next_open", "moc"],
    "setups.episodic_pivot.enabled": [True, False],
    "setups.episodic_pivot.min_gap_pct": [5.0, 7.5, 10.0, 15.0, 20.0],
    "setups.episodic_pivot.min_opening_volume_ratio": [1.0, 1.5, 2.0, 3.0, 4.0, 5.0],
    "setups.episodic_pivot.opening_volume_mode": ["window_end", "by_deadline"],
    "setups.episodic_pivot.opening_volume_basis": ["daily", "same_window"],
    "setups.episodic_pivot.require_fresh_cross": [False, True],
    "setups.episodic_pivot.reentry_after_stop": [False, True],
    "setups.episodic_pivot.breakeven_after_2r": [False, True],
    "setups.episodic_pivot.opening_volume_window_minutes": [5, 10, 20, 30, 60],
    "setups.episodic_pivot.ah_pm_mode": ["off", "proxy", "full"],
    "setups.episodic_pivot.premarket_gate_source_mode": [
        "precomputed_preferred",
        "require_precomputed",
        "proxy_only",
    ],
    "setups.episodic_pivot.orh_window_minutes": [5, 15, 30, 60],
    "setups.episodic_pivot.entry_ladder_minutes": [[1, 5, 60], [1, 5, 30], [1, 3, 5], [1, 15, 60]],
    "setups.episodic_pivot.stop_mode": ["running_lod", "running_lod_at_entry", "dminus1_open", "dminus1_low"],
    "setups.episodic_pivot.stop_cap_mode": ["hard", "warn", "off"],
    "setups.episodic_pivot.atr_period": [10, 14, 21, 30],
    "setups.episodic_pivot.adr_period": [14, 21, 30, 42],
    "setups.episodic_pivot.max_stop_multiple": [0.5, 0.75, 1.0, 1.25, 1.5],
    "setups.episodic_pivot.max_stop_multiple_hard": [1.0, 1.25, 1.5, 2.0, 2.5],
    "setups.episodic_pivot.max_prior_runup_pct": [None, 50.0, 75.0, 100.0, 150.0],
    "setups.episodic_pivot.trailing_ma_days": [10, 20, 50, 100, 200],
    "setups.episodic_pivot.trailing_switch_mode": ["ma_above_initial_stop"],
    "setups.episodic_pivot.ma_exit_execution": ["next_open", "moc"],
    "setups.episodic_pivot.allow_scale_in": [True, False],
    "execution.initial_cash": [50000.0, 100000.0, 150000.0, 250000.0],
    "execution.max_positions": [5, 8, 10, 15, 20],
    "execution.risk_per_trade": [0.005, 0.0075, 0.01, 0.015, 0.02],
    "execution.max_position_fraction": [None, 0.1, 0.2, 0.3],
    "execution.max_overnight_fraction": [None, 0.1, 0.2, 0.3],
    "execution.reserve_trading_costs": [False, True],
    "execution.commission_per_share": [0.0, 0.001, 0.005, 0.01],
    "execution.min_commission": [0.0, 0.5, 1.0, 2.0],
    "execution.slippage_bps": [0.0, 2.5, 5.0, 10.0, 15.0],
    "execution.leakage_guard": ["strict_t_plus_1"],
    "execution.order_session_scope": ["rth_only", "full"],
    "execution.exit_session_scope": ["rth_only", "full"],
    "execution.entry_margin_buffer_pct": [0.0, 0.01, 0.02, 0.05],
    "execution.max_order_error_rate": [0.0, 0.005, 0.01, 0.02],
    "execution.long_only": [True, False],
    "execution.force_flatten_on_end": [True, False],
    "execution.allow_overnight": [True, False],
    "execution.max_holding_days": [None, 1, 3, 5, 10, 20],
}


def _section_from_path(
    path: str,
) -> Literal[
    "Data",
    "Universe",
    "Period",
    "Common Breakout",
    "Episodic Pivot",
    "Execution",
    "Runner",
    "Output",
]:
    if path.startswith("data."):
        return "Data"
    if path.startswith("universe."):
        return "Universe"
    if path.startswith("period."):
        return "Period"
    if path.startswith("setups.common_breakout."):
        return "Common Breakout"
    if path.startswith("setups.episodic_pivot."):
        return "Episodic Pivot"
    if path.startswith("execution."):
        return "Execution"
    if path.startswith("runner."):
        return "Runner"
    return "Output"


def _titleize(raw: str) -> str:
    if raw == "orh":
        return "ORH"
    if raw == "ma":
        return "MA"
    if raw == "adr":
        return "ADR"
    if raw == "atr":
        return "ATR"
    if raw == "rth":
        return "RTH"
    if raw == "ah":
        return "AH"
    if raw == "pm":
        return "PM"
    if raw == "pct":
        return "%"
    if raw == "bps":
        return "bps"
    return raw.capitalize()


def _label_from_path(path: str) -> str:
    leaf = path.rsplit(".", 1)[-1]
    return " ".join(_titleize(part) for part in leaf.split("_"))


def _default_value_for_field(default: Any, default_factory: Any | None) -> Any:
    if default is not None and str(default) != "PydanticUndefined":
        return default
    if default_factory is not None:
        try:
            return default_factory()
        except Exception:
            return None
    return None


def _annotation_kind(
    annotation: Any,
) -> tuple[
    Literal[
        "int",
        "float",
        "bool",
        "enum",
        "str",
        "path",
        "date",
        "int_list",
        "str_list",
        "optional_int",
        "optional_float",
        "optional_path",
    ],
    list[Any] | None,
]:
    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin is Literal:
        return "enum", list(args)

    if annotation is bool:
        return "bool", [True, False]
    if annotation is int:
        return "int", None
    if annotation is float:
        return "float", None
    if annotation is str:
        return "str", None
    if annotation is Path:
        return "path", None
    if annotation is date:
        return "date", None

    if origin in {list, tuple} and args:
        inner = args[0]
        if inner is int:
            return "int_list", None
        if inner is str:
            return "str_list", None

    if origin in (Union, UnionType):
        non_none = [arg for arg in args if arg is not type(None)]
        if len(non_none) == 1:
            inner = non_none[0]
            if get_origin(inner) is Annotated:
                inner = get_args(inner)[0]
            if inner is int:
                return "optional_int", None
            if inner is float:
                return "optional_float", None
            if inner is Path:
                return "optional_path", None
            if get_origin(inner) is Literal:
                return "enum", list(get_args(inner))

    return "str", None


def _iter_leaf_fields(model: type[BaseModel], prefix: str = "") -> list[tuple[str, Any, Any]]:
    out: list[tuple[str, Any, Any]] = []
    for name, field in model.model_fields.items():
        path = f"{prefix}.{name}" if prefix else name
        annotation = field.annotation

        try:
            if isinstance(annotation, type) and issubclass(annotation, BaseModel):
                out.extend(_iter_leaf_fields(annotation, path))
                continue
        except Exception:
            pass

        origin = get_origin(annotation)
        if origin in (Union, UnionType):
            non_none = [arg for arg in get_args(annotation) if arg is not type(None)]
            if len(non_none) == 1:
                inner = non_none[0]
                try:
                    if isinstance(inner, type) and issubclass(inner, BaseModel):
                        out.extend(_iter_leaf_fields(inner, path))
                        continue
                except Exception:
                    pass

        default = _default_value_for_field(field.default, field.default_factory)
        out.append((path, annotation, default))
    return out


def _build_field_specs() -> list[ScenarioFieldSpec]:
    specs: list[ScenarioFieldSpec] = []
    for path, annotation, _default in _iter_leaf_fields(RunConfig):
        section = _section_from_path(path)
        kind, enum_values = _annotation_kind(annotation)
        sweep_enabled = path.startswith(_SWEEP_PATHS)
        lock_only = not sweep_enabled or path in INACTIVE_SWEEP_FIELDS

        allowed_values = enum_values
        if sweep_enabled:
            curated = CURATED_SWEEP_VALUES.get(path)
            if curated is not None:
                allowed_values = list(curated)
            elif kind == "bool":
                allowed_values = [True, False]
            elif kind == "enum" and enum_values is not None:
                allowed_values = list(enum_values)
            else:
                allowed_values = []

        specs.append(
            ScenarioFieldSpec(
                path=path,
                section=section,
                kind=kind,
                allowed_values=allowed_values,
                sweep_enabled=sweep_enabled,
                lock_only=lock_only,
                label=_label_from_path(path),
                help_text=(
                    "WP14 uses high_20, entry ladder [5], rising_contact and [10, 20]. "
                    "Only wp9 also supports opening and base. Legacy keeps historical settings."
                    if path == "setups.common_breakout.formation_profile" else path
                ),
            )
        )

    section_rank = {name: idx for idx, name in enumerate(SECTION_ORDER)}
    specs.sort(key=lambda item: (section_rank.get(item.section, 99), item.path))
    return specs


SCENARIO_FIELD_SPECS: list[ScenarioFieldSpec] = _build_field_specs()
SCENARIO_FIELD_MAP: dict[str, ScenarioFieldSpec] = {spec.path: spec for spec in SCENARIO_FIELD_SPECS}
SWEEP_PARAM_SPECS: list[ScenarioFieldSpec] = [spec for spec in SCENARIO_FIELD_SPECS if spec.sweep_enabled]
GROUP_ORDER: list[Literal["Common Breakout", "Episodic Pivot", "Execution"]] = [
    "Common Breakout",
    "Episodic Pivot",
    "Execution",
]


def scenario_draft_key(base_config_fingerprint: str) -> str:
    return f"scenario_draft_v3:{base_config_fingerprint}"


def _short_name(dotted: str) -> str:
    return dotted.rsplit(".", 1)[-1]


def get_nested(data: dict[str, Any], dotted_key: str) -> Any:
    target: Any = data
    for part in dotted_key.split("."):
        if not isinstance(target, dict):
            return None
        target = target.get(part)
        if target is None:
            return None
    return target


def set_nested(data: dict[str, Any], dotted_key: str, value: Any) -> None:
    parts = dotted_key.split(".")
    target = data
    for part in parts[:-1]:
        if part not in target or not isinstance(target[part], dict):
            target[part] = {}
        target = target[part]
    target[parts[-1]] = value


def format_value(value: Any) -> str:
    if value is None:
        return "None"
    if isinstance(value, float):
        text = f"{value:.8f}".rstrip("0").rstrip(".")
        return text if text else "0"
    if isinstance(value, list):
        return ", ".join(format_value(item) for item in value)
    return str(value)


def _normalize_option_payload(value: Any) -> Any:
    if isinstance(value, Path):
        return {"__type__": "path", "value": str(value)}
    if isinstance(value, date):
        return {"__type__": "date", "value": value.isoformat()}
    return value


def _denormalize_option_payload(value: Any) -> Any:
    if isinstance(value, dict):
        kind = value.get("__type__")
        if kind == "path":
            return host_path(str(value.get("value") or ""))
        if kind == "date":
            return str(value.get("value") or "")
    return value


def encode_option_value(value: Any) -> str:
    payload = _normalize_option_payload(value)
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def decode_option_value(token: str) -> Any:
    try:
        parsed = json.loads(str(token))
    except Exception:
        return token
    return _denormalize_option_payload(parsed)


def option_tokens_map(values: list[Any]) -> tuple[dict[str, str], dict[str, Any]]:
    options: dict[str, str] = {}
    decode_map: dict[str, Any] = {}
    for value in values:
        token = encode_option_value(value)
        options[token] = format_value(value)
        decode_map[token] = value
    return options, decode_map


def normalize_multi_select_value(raw: Any) -> list[Any]:
    if isinstance(raw, list):
        return list(raw)
    if isinstance(raw, (tuple, set)):
        return list(raw)
    if raw in (None, ""):
        return []
    return [raw]


def _parse_int_list(raw_value: Any) -> list[int]:
    if isinstance(raw_value, list):
        out: list[int] = []
        for item in raw_value:
            if not float(item).is_integer():
                raise ValueError("Expected an integer number of minutes")
            minute = int(float(item))
            if minute <= 0:
                raise ValueError("list values must be > 0")
            if minute not in out:
                out.append(minute)
        if not out:
            raise ValueError("list value must not be empty")
        return out

    text = str(raw_value or "").strip()
    if not text:
        raise ValueError("list value must not be empty")
    out = []
    for token in text.replace(";", ",").split(","):
        t = token.strip()
        if not t:
            continue
        if not float(t).is_integer():
            raise ValueError("Expected an integer number of minutes")
        minute = int(float(t))
        if minute <= 0:
            raise ValueError("list values must be > 0")
        if minute not in out:
            out.append(minute)
    if not out:
        raise ValueError("list value must not be empty")
    return out


def _coerce_param_kind(spec: ScenarioFieldSpec, raw_value: Any) -> Any:
    if spec.kind == "optional_int":
        if raw_value in (None, ""):
            return None
        if not float(raw_value).is_integer():
            raise ValueError(f"{spec.label}: expected integer")
        return int(float(raw_value))

    if spec.kind == "optional_float":
        if raw_value in (None, ""):
            return None
        return float(raw_value)

    if spec.kind == "optional_path":
        if raw_value in (None, ""):
            return None
        return str(raw_value)

    if raw_value is None:
        raise ValueError(f"{spec.label}: value is required")

    if spec.kind == "int":
        if not float(raw_value).is_integer():
            raise ValueError(f"{spec.label}: expected integer")
        return int(float(raw_value))

    if spec.kind == "float":
        return float(raw_value)

    if spec.kind == "bool":
        if isinstance(raw_value, bool):
            return raw_value
        text = str(raw_value).strip().lower()
        if text in {"1", "true", "yes", "on"}:
            return True
        if text in {"0", "false", "no", "off"}:
            return False
        raise ValueError(f"{spec.label}: expected boolean")

    if spec.kind == "enum":
        return str(raw_value)

    if spec.kind == "str":
        return str(raw_value)

    if spec.kind == "path":
        return str(raw_value)

    if spec.kind == "date":
        return str(raw_value)

    if spec.kind == "int_list":
        return _parse_int_list(raw_value)

    if spec.kind == "str_list":
        if isinstance(raw_value, list):
            return [str(item).strip().upper() for item in raw_value if str(item).strip()]
        text = str(raw_value or "").strip()
        if not text:
            return []
        return [part.strip().upper() for part in text.replace("\n", ",").split(",") if part.strip()]

    raise ValueError(f"{spec.label}: unsupported parameter kind")


def coerce_param_value(
    spec: ScenarioFieldSpec,
    raw_value: Any,
    *,
    allowed_values: list[Any] | None = None,
) -> Any:
    parsed = _coerce_param_kind(spec, raw_value)
    allowed = allowed_values if allowed_values is not None else spec.allowed_values
    if spec.kind == "enum" and not allowed:
        raise ValueError(f"{spec.label}: enum has no allowed values")
    if allowed is not None and allowed and parsed not in allowed:
        raise ValueError(f"{spec.label}: unsupported option '{parsed}'")
    return parsed


def effective_row_options(
    spec: ScenarioFieldSpec,
    *,
    baseline_value: Any | None = None,
    row_state: SweepRowState | None = None,
) -> list[Any]:
    options = list(spec.allowed_values or [])
    candidates: list[Any] = []
    if baseline_value is not None:
        candidates.append(baseline_value)
    if row_state is not None:
        if row_state.lock_value is not None:
            candidates.append(row_state.lock_value)
        candidates.extend(list(row_state.sweep_values or []))

    for raw in candidates:
        try:
            parsed = _coerce_param_kind(spec, raw)
        except Exception:
            continue
        if parsed not in options:
            options.append(parsed)

    return options


def selected_values_from_row_state(
    spec: ScenarioFieldSpec,
    row_state: SweepRowState,
    *,
    allowed_values: list[Any] | None = None,
) -> list[Any]:
    mode = str(row_state.mode or "off").strip().lower()
    if mode not in {"off", "lock", "sweep"}:
        mode = "off"

    if mode == "off":
        raw_values: list[Any] = []
    elif mode == "lock":
        raw_values = [] if row_state.lock_value is None else [row_state.lock_value]
    else:
        raw_values = list(row_state.sweep_values or [])

    allowed = allowed_values if allowed_values is not None else effective_row_options(spec, row_state=row_state)
    parsed_values: list[Any] = []
    for raw in raw_values:
        try:
            parsed = coerce_param_value(spec, raw, allowed_values=allowed)
        except Exception:
            continue
        if parsed not in parsed_values:
            parsed_values.append(parsed)

    if spec.lock_only and len(parsed_values) > 1:
        return parsed_values[:1]
    return parsed_values


def apply_selected_values_to_row_state(
    spec: ScenarioFieldSpec,
    row_state: SweepRowState,
    selected_values: list[Any],
    *,
    allowed_values: list[Any] | None = None,
) -> list[Any]:
    allowed = allowed_values if allowed_values is not None else effective_row_options(spec, row_state=row_state)
    parsed_values: list[Any] = []
    for raw in list(selected_values):
        parsed = coerce_param_value(spec, raw, allowed_values=allowed)
        if parsed not in parsed_values:
            parsed_values.append(parsed)

    if spec.lock_only and len(parsed_values) > 1:
        parsed_values = parsed_values[:1]

    count = len(parsed_values)
    if count == 0:
        row_state.mode = "off"
        row_state.lock_value = None
        row_state.sweep_values = []
    elif count == 1:
        row_state.mode = "lock"
        row_state.lock_value = parsed_values[0]
        row_state.sweep_values = []
    else:
        row_state.mode = "sweep"
        row_state.lock_value = parsed_values[0]
        row_state.sweep_values = list(parsed_values)

    return parsed_values


def derive_mode_label_and_count(
    spec: ScenarioFieldSpec,
    row_state: SweepRowState,
    *,
    allowed_values: list[Any] | None = None,
) -> tuple[Literal["off", "lock", "sweep"], str, int]:
    selected = selected_values_from_row_state(spec, row_state, allowed_values=allowed_values)
    count = len(selected)
    if count == 0:
        return "off", "OFF (0)", 0
    if count == 1:
        return "lock", "LOCK (1)", 1
    return "sweep", f"SWEEP ({count})", count


def collect_off_row_labels(row_states: dict[str, SweepRowState]) -> list[str]:
    labels: list[str] = []
    for spec in SWEEP_PARAM_SPECS:
        row = row_states.get(spec.path)
        if row is None:
            continue
        mode, _label, _count = derive_mode_label_and_count(spec, row)
        if mode == "off":
            labels.append(spec.label)
    return labels


def mode_badge_classes(mode: Literal["off", "lock", "sweep"]) -> str:
    if mode == "off":
        return "bg-slate-200 text-slate-700"
    if mode == "lock":
        return "bg-blue-100 text-blue-700"
    return "bg-amber-100 text-amber-800"


def _dedupe_values(values: list[Any]) -> list[Any]:
    out: list[Any] = []
    for value in values:
        if value not in out:
            out.append(value)
    return out


def build_grid_values(
    row_states: dict[str, SweepRowState],
) -> tuple[dict[str, list[Any]], list[str], list[int], int]:
    grid: dict[str, list[Any]] = {}
    errors: list[str] = []
    sweep_lengths: list[int] = []
    lock_count = 0

    for spec in SWEEP_PARAM_SPECS:
        state = row_states.get(spec.path)
        if state is None:
            continue

        selected = selected_values_from_row_state(spec, state)
        selected = _dedupe_values(selected)
        if not selected:
            continue

        if len(selected) == 1:
            grid[spec.path] = [selected[0]]
            lock_count += 1
            continue

        if spec.lock_only:
            errors.append(f"{spec.label}: this row is lock-only.")
            continue

        grid[spec.path] = selected
        sweep_lengths.append(len(selected))

    return grid, errors, sweep_lengths, lock_count


def scenario_count(grid_values: dict[str, list[Any]]) -> int:
    if not grid_values:
        return 1
    total = 1
    for values in grid_values.values():
        total *= max(1, len(values))
    return total


def scenario_count_expression(sweep_lengths: list[int], lock_count: int, count: int) -> str:
    if sweep_lengths:
        parts = " x ".join(str(length) for length in sweep_lengths)
        return f"{parts} = {count} scenarios"
    if lock_count > 0:
        return "lock-only = 1 scenario"
    return "baseline-only = 1 scenario"


def validate_name_template(template: str) -> tuple[bool, str]:
    raw = str(template or "").strip()
    if not raw:
        return False, "Name template is required."

    tokens = re.findall(r"\{([^{}]+)\}", raw)
    unknown = sorted({token for token in tokens if token not in _ALLOWED_NAME_TOKENS})
    if unknown:
        return False, f"Unknown template token(s): {', '.join(unknown)}"
    return True, ""


def render_name_template(template: str, index: int) -> str:
    out = template
    out = out.replace("{index03}", f"{index:03d}")
    out = out.replace("{index}", str(index))
    return out


def config_fingerprint(config: RunConfig) -> str:
    payload = config.model_dump(mode="json")
    text = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def default_row_states(config: RunConfig) -> dict[str, SweepRowState]:
    config_dict = config.model_dump(mode="json")
    out: dict[str, SweepRowState] = {}
    for spec in SWEEP_PARAM_SPECS:
        base_value = get_nested(config_dict, spec.path)
        row = SweepRowState(mode="off", lock_value=None, sweep_values=[])
        options = effective_row_options(spec, baseline_value=base_value, row_state=row)
        selected: list[Any] = []
        if base_value is not None:
            try:
                selected = [coerce_param_value(spec, base_value, allowed_values=options)]
            except Exception:
                selected = []
        apply_selected_values_to_row_state(spec, row, selected, allowed_values=options)
        out[spec.path] = row
    return out


def serialize_row_states(row_states: dict[str, SweepRowState]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for path, state in row_states.items():
        payload[path] = {
            "mode": state.mode,
            "lock_value": state.lock_value,
            "sweep_values": list(state.sweep_values or []),
        }
    return payload


def load_row_states_from_payload(
    *,
    config: RunConfig,
    payload: dict[str, Any] | None,
    strict: bool = False,
) -> dict[str, SweepRowState]:
    row_states = default_row_states(config)
    if not payload:
        return row_states

    if str(payload.get("schema_version") or "") != "3.0.0":
        return row_states

    rows = payload.get("rows")
    if not isinstance(rows, dict):
        return row_states

    config_dict = config.model_dump(mode="json")

    for path, item in rows.items():
        if path not in row_states or not isinstance(item, dict):
            if strict:
                raise ValueError(f"Invalid scenario row: {path}")
            continue
        spec = SCENARIO_FIELD_MAP.get(path)
        if spec is None or not spec.sweep_enabled:
            continue

        mode = str(item.get("mode", "off")).strip().lower()
        if strict and (
            mode not in {"off", "lock", "sweep"}
            or "mode" not in item
            or (spec.lock_only and mode == "sweep")
            or set(item) - {"mode", "lock_value", "sweep_values"}
        ):
            raise ValueError(f"Invalid scenario mode or fields: {path}")
        if mode not in {"off", "lock", "sweep"}:
            mode = "off"
        if spec.lock_only and mode == "sweep":
            mode = "lock"

        if mode == "off":
            raw_selected: list[Any] = []
        elif mode == "lock":
            raw_selected = [] if "lock_value" not in item else [item.get("lock_value")]
        else:
            raw_values = item.get("sweep_values")
            raw_selected = list(raw_values) if isinstance(raw_values, list) else []

        draft_values = item.get("sweep_values")
        draft_state = SweepRowState(
            mode=mode,
            lock_value=item.get("lock_value"),
            sweep_values=list(draft_values) if isinstance(draft_values, list) else [],
        )
        base_value = get_nested(config_dict, spec.path)
        options = effective_row_options(spec, baseline_value=base_value, row_state=draft_state)
        try:
            parsed = apply_selected_values_to_row_state(spec, row_states[path], raw_selected, allowed_values=options)
            if strict and (row_states[path].mode != mode or len(parsed) != len(raw_selected)):
                raise ValueError(f"Inconsistent selection: {path}")
        except Exception as exc:
            if strict:
                raise ValueError(f"Invalid scenario row {path}: {exc}") from exc
            continue

    return row_states


def validated_scenario(payload: dict[str, Any]) -> dict[str, Any]:
    """Build the complete replacement without mutating the active scenario."""
    from backtester.config import SweepConfig
    from backtester.sweep.grid import expand_sweep

    if payload.get("schema_version") != "3.0.0":
        raise ValueError("Unsupported scenario version")
    if set(payload) - {
        "schema_version",
        "base_config",
        "rows",
        "single_values",
        "name_template",
        "base_source_mode",
        "base_source_ref",
    }:
        raise ValueError("Unknown scenario fields")
    base = RunConfig.model_validate(payload.get("base_config"))
    raw = payload.get("single_values")
    if not isinstance(payload.get("rows"), dict) or not isinstance(raw, dict):
        raise ValueError("Missing scenario fields")
    rows = load_row_states_from_payload(config=base, payload=payload, strict=True)
    single = build_empty_single_values(base)
    for key, value in raw.items():
        if key not in single:
            raise ValueError(f"Unknown scenario field: {key}")
        single[key] = coerce_param_value(SCENARIO_FIELD_MAP[key], value)
    template = payload.get("name_template")
    mode = payload.get("base_source_mode", "current")
    if (
        not isinstance(template, str)
        or not validate_name_template(template)[0]
        or mode not in ("current", "recent", "yaml")
    ):
        raise ValueError("Invalid name template or scenario source")
    effective = build_effective_config(base, rows, single)
    grid, errors, _, _ = build_grid_values(rows)
    errors += guard_errors_for_rows(base_config=effective, row_states=rows)
    if errors:
        raise ValueError(" / ".join(errors))
    if scenario_count(grid) > MAX_COMBOS:
        raise ValueError("Too many combinations")
    expand_sweep(SweepConfig(base_config=Path("inline"), grid={"values": grid}), effective)
    return {
        "base_config": base,
        "row_states": rows,
        "single_values": single,
        "base_config_fingerprint": config_fingerprint(base),
        "base_source_mode": mode,
        "base_source_ref": payload.get("base_source_ref"),
    }


def build_effective_config(
    base_config: RunConfig,
    row_states: dict[str, SweepRowState],
    single_values: dict[str, Any],
) -> RunConfig:
    base_dict = base_config.model_dump(mode="json")

    for path, value in single_values.items():
        spec = SCENARIO_FIELD_MAP.get(path)
        if spec is None or spec.sweep_enabled:
            continue
        parsed = coerce_param_value(spec, value, allowed_values=spec.allowed_values)
        set_nested(base_dict, path, parsed)

    for spec in SWEEP_PARAM_SPECS:
        row = row_states.get(spec.path)
        if row is None:
            continue
        options = effective_row_options(spec, baseline_value=get_nested(base_dict, spec.path), row_state=row)
        selected = selected_values_from_row_state(spec, row, allowed_values=options)
        if selected:
            set_nested(base_dict, spec.path, selected[0])

    return RunConfig.model_validate(base_dict)


def guard_errors_for_rows(
    *,
    base_config: RunConfig,
    row_states: dict[str, SweepRowState],
) -> list[str]:
    errors: list[str] = []
    base_dict = base_config.model_dump(mode="json")

    def values_for(path: str) -> list[Any]:
        spec = SCENARIO_FIELD_MAP[path]
        row = row_states.get(path)
        base_value = get_nested(base_dict, path)
        if row is None:
            return [base_value]
        options = effective_row_options(spec, baseline_value=base_value, row_state=row)
        selected = selected_values_from_row_state(spec, row, allowed_values=options)
        return selected or [base_value]

    cb_enabled_values = values_for("setups.common_breakout.enabled")
    ep_enabled_values = values_for("setups.episodic_pivot.enabled")
    if False in cb_enabled_values and False in ep_enabled_values:
        errors.append(
            "Setup enabled selections can create scenarios with both setups disabled; this violates RunConfig guards."
        )

    ep_soft = values_for("setups.episodic_pivot.max_stop_multiple")
    ep_hard = values_for("setups.episodic_pivot.max_stop_multiple_hard")
    if ep_soft and ep_hard and max(ep_soft) > min(ep_hard):
        errors.append("Episodic Pivot Max Stop Multiple Hard must be >= Max Stop Multiple for all combinations.")

    return errors


def build_preview_rows(
    expanded: list[tuple[str, dict[str, Any], RunConfig]],
    base_dict: dict[str, Any],
    *,
    limit: int = 100,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx, (scenario_name, combo, _cfg) in enumerate(expanded[:limit], start=1):
        changed: list[str] = []
        for path in sorted(combo.keys()):
            value = combo[path]
            if get_nested(base_dict, path) == value:
                continue
            changed.append(f"{_short_name(path)}={format_value(value)}")
        rows.append(
            {
                "scenario_id": idx,
                "scenario_name": scenario_name,
                "key_params": ", ".join(changed) if changed else "(no override)",
            }
        )
    return rows


def has_any_sweep_values(row_states: dict[str, SweepRowState]) -> bool:
    for spec in SWEEP_PARAM_SPECS:
        row = row_states.get(spec.path)
        if row is None:
            continue
        mode, _label, _count = derive_mode_label_and_count(spec, row)
        if mode == "sweep":
            return True
    return False


def sync_rows_from_baseline_to_lock(row_states: dict[str, SweepRowState], base_dict: dict[str, Any]) -> None:
    for spec in SWEEP_PARAM_SPECS:
        row = row_states.get(spec.path)
        if row is None:
            continue
        base_value = get_nested(base_dict, spec.path)
        options = effective_row_options(spec, baseline_value=base_value, row_state=row)
        selected: list[Any] = []
        if base_value is not None:
            try:
                selected = [coerce_param_value(spec, base_value, allowed_values=options)]
            except Exception:
                selected = []
        apply_selected_values_to_row_state(spec, row, selected, allowed_values=options)


def build_empty_single_values(config: RunConfig) -> dict[str, Any]:
    config_dict = config.model_dump(mode="json")
    out: dict[str, Any] = {}
    for spec in SCENARIO_FIELD_SPECS:
        if spec.sweep_enabled:
            continue
        out[spec.path] = get_nested(config_dict, spec.path)
    return out


def ensure_registry_complete() -> tuple[bool, str]:
    paths = {spec.path for spec in SCENARIO_FIELD_SPECS}
    required = {path for path, _annotation, _default in _iter_leaf_fields(RunConfig)}
    missing = sorted(required - paths)
    if missing:
        return False, f"Missing field specs: {', '.join(missing[:5])}"

    missing_curated = [
        spec.path
        for spec in SWEEP_PARAM_SPECS
        if spec.path not in CURATED_SWEEP_VALUES and spec.kind not in {"bool", "enum"}
    ]
    if missing_curated:
        return False, f"Missing curated sweep values: {', '.join(missing_curated[:5])}"

    return True, ""
