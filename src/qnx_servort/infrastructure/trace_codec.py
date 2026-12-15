"""Decode native host_sim_cli JSON telemetry into domain models."""

import json
import math
from pathlib import Path
from typing import cast

from qnx_servort.core.models import ScenarioName, SimulationTrace, TelemetrySample
from qnx_servort.errors import ExecutionError, ValidationError


def load_trace_file(path: Path) -> SimulationTrace:
    """Read a recorded JSON trace from disk and decode it."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ExecutionError(f"cannot read trace file {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ExecutionError(f"trace file {path} is not valid UTF-8: {exc}") from exc
    return decode_trace(text)


def decode_trace(text: str) -> SimulationTrace:
    """Parse simulator stdout (or a recorded file) into a SimulationTrace."""
    try:
        raw: object = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ExecutionError(f"trace is not valid JSON: {exc}") from exc
    return parse_trace(raw)


def parse_trace(raw: object) -> SimulationTrace:
    """Validate an already-parsed JSON payload against the trace schema."""
    mapping = _as_mapping(raw, "trace")
    scenario_raw = _as_str(_field(mapping, "scenario"), "scenario")
    try:
        scenario = ScenarioName(scenario_raw)
    except ValueError as exc:
        raise ExecutionError(f"unknown scenario {scenario_raw!r} in trace") from exc
    period = _as_float(_field(mapping, "control_period_s"), "control_period_s")
    fault_t = _optional_float(mapping.get("fault_t_s"), "fault_t_s")
    samples_raw = _field(mapping, "samples")
    if not isinstance(samples_raw, list):
        raise ExecutionError("trace field 'samples' must be a JSON array")
    items = cast(list[object], samples_raw)
    samples = tuple(_parse_sample(item, index) for index, item in enumerate(items))
    previous_t = -math.inf
    for sample in samples:
        if sample.t_s < previous_t:
            raise ExecutionError("sample times must be monotonically non-decreasing")
        previous_t = sample.t_s
    try:
        return SimulationTrace(
            scenario=scenario,
            control_period_s=period,
            samples=samples,
            fault_t_s=fault_t,
        )
    except ValidationError as exc:
        raise ExecutionError(f"invalid trace: {exc}") from exc


def _parse_sample(raw: object, index: int) -> TelemetrySample:
    context = f"samples[{index}]"
    mapping = _as_mapping(raw, context)
    theta_raw = mapping.get("theta_rad")
    omega_raw = mapping.get("omega_rad_s")
    # JSON null encodes an invalid (NaN) sensor reading from the native simulator.
    theta = math.nan if theta_raw is None else _as_float(theta_raw, f"{context}.theta_rad")
    omega = math.nan if omega_raw is None else _as_float(omega_raw, f"{context}.omega_rad_s")
    return TelemetrySample(
        t_s=_as_float(_field(mapping, "t_s"), f"{context}.t_s"),
        theta_rad=theta,
        omega_rad_s=omega,
        torque_nm=_as_float(_field(mapping, "torque_nm"), f"{context}.torque_nm"),
        state=_as_str(_field(mapping, "state"), f"{context}.state"),
        deadline_miss=_as_bool(mapping.get("deadline_miss", False), f"{context}.deadline_miss"),
        watchdog_miss=_as_bool(mapping.get("watchdog_miss", False), f"{context}.watchdog_miss"),
    )


def _field(mapping: dict[str, object], key: str) -> object:
    if key not in mapping:
        raise ExecutionError(f"trace is missing required field {key!r}")
    return mapping[key]


def _as_mapping(value: object, context: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ExecutionError(f"{context} must be a JSON object")
    # JSON object keys are always strings, so this cast is sound after the check.
    return cast(dict[str, object], value)


def _as_str(value: object, context: str) -> str:
    if not isinstance(value, str):
        raise ExecutionError(f"{context} must be a JSON string")
    return value


def _as_float(value: object, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ExecutionError(f"{context} must be a JSON number")
    result = float(value)
    if not math.isfinite(result):
        raise ExecutionError(f"{context} must be finite")
    return result


def _optional_float(value: object, context: str) -> float | None:
    if value is None:
        return None
    return _as_float(value, context)


def _as_bool(value: object, context: str) -> bool:
    if not isinstance(value, bool):
        raise ExecutionError(f"{context} must be a JSON boolean")
    return value
