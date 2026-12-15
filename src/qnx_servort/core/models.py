"""Pure domain models: telemetry traces, the control envelope, and evaluation results."""

import math
from dataclasses import dataclass
from enum import StrEnum

from qnx_servort.errors import ValidationError

STATE_INIT = "INIT"
STATE_ARMED = "ARMED"
STATE_ACTIVE = "ACTIVE"
STATE_FAULT_SAFE_BRAKE = "FAULT_SAFE_BRAKE"


class ScenarioName(StrEnum):
    """Deterministic scenarios the native host simulator can run."""

    STEP_RESPONSE = "step_response"
    LOAD_DISTURBANCE = "load_disturbance"
    DEADLINE_OVERRUN = "deadline_overrun"
    WATCHDOG_STARVATION = "watchdog_starvation"
    NAN_SENSOR = "nan_sensor"


ALL_SCENARIOS: tuple[ScenarioName, ...] = tuple(ScenarioName)

# Scenarios that inject a fault and therefore MUST end in a latched FAULT_SAFE_BRAKE.
FAULT_SCENARIOS: frozenset[ScenarioName] = frozenset(
    {
        ScenarioName.DEADLINE_OVERRUN,
        ScenarioName.WATCHDOG_STARVATION,
        ScenarioName.NAN_SENSOR,
    }
)


@dataclass(frozen=True)
class TelemetrySample:
    """One 1 kHz control tick of telemetry.

    ``theta_rad`` may be NaN: the native trace encodes an invalid encoder reading
    as JSON null, which the infrastructure decoder maps to NaN.
    """

    t_s: float
    theta_rad: float
    omega_rad_s: float
    torque_nm: float
    state: str
    deadline_miss: bool = False
    watchdog_miss: bool = False


@dataclass(frozen=True)
class SimulationTrace:
    """A deterministic telemetry trace produced by one native scenario run.

    ``fault_t_s`` is the fault *detection* instant: the injection tick for
    deadline overruns and NaN sensors, and the watchdog timeout expiry for
    pulse starvation. None for healthy scenarios.
    """

    scenario: ScenarioName
    control_period_s: float
    samples: tuple[TelemetrySample, ...]
    fault_t_s: float | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.control_period_s) or self.control_period_s <= 0.0:
            raise ValidationError("control_period_s must be a positive finite number")
        if not self.samples:
            raise ValidationError("trace must contain at least one sample")


@dataclass(frozen=True)
class ControlEnvelope:
    """Acceptance limits a trace must satisfy to pass verification."""

    target_rad: float = 1.0
    settling_band_fraction: float = 0.02
    max_rise_time_s: float = 0.5
    max_settling_time_s: float = 1.2
    max_overshoot_pct: float = 10.0
    max_steady_state_error_rad: float = 0.02
    max_deadline_misses: int = 0
    max_failsafe_latency_ticks: float = 1.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.target_rad) or self.target_rad == 0.0:
            raise ValidationError("target_rad must be a non-zero finite number")
        if not 0.0 < self.settling_band_fraction < 1.0:
            raise ValidationError("settling_band_fraction must be between 0 and 1")
        limits = (
            self.max_rise_time_s,
            self.max_settling_time_s,
            self.max_overshoot_pct,
            self.max_steady_state_error_rad,
            self.max_failsafe_latency_ticks,
        )
        if any(not math.isfinite(limit) or limit < 0.0 for limit in limits):
            raise ValidationError("envelope limits must be finite and non-negative")
        if self.max_deadline_misses < 0:
            raise ValidationError("max_deadline_misses must be non-negative")


@dataclass(frozen=True)
class EnvelopeResult:
    """Outcome of evaluating one trace against the envelope.

    Performance fields are None when not applicable (fault scenarios only
    check the fail-safe transition; healthy scenarios never brake).
    """

    scenario: ScenarioName
    passed: bool
    violations: tuple[str, ...]
    rise_time_s: float | None = None
    settling_time_s: float | None = None
    overshoot_pct: float | None = None
    steady_state_error_rad: float | None = None
    deadline_misses: int = 0
    failsafe_latency_ticks: float | None = None
