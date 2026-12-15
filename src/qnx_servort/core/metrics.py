"""Pure envelope evaluation: performance metrics and fail-safe timing checks."""

import math

from qnx_servort.core.models import (
    FAULT_SCENARIOS,
    STATE_FAULT_SAFE_BRAKE,
    ControlEnvelope,
    EnvelopeResult,
    SimulationTrace,
    TelemetrySample,
)

RISE_LOW_FRACTION = 0.1
RISE_HIGH_FRACTION = 0.9
_LATENCY_EPSILON_TICKS = 1e-6


def evaluate_trace(trace: SimulationTrace, envelope: ControlEnvelope) -> EnvelopeResult:
    """Compute metrics for one trace and collect every envelope violation."""
    violations: list[str] = []
    deadline_misses = sum(1 for sample in trace.samples if sample.deadline_miss)

    # Dispatch on scenario identity, never on the trace's own fault_t_s: a fault scenario
    # whose watchdog never braked (no fault_t_s) must fail, and a healthy scenario that
    # braked spuriously must not be judged by the fail-safe rules.
    if trace.scenario in FAULT_SCENARIOS:
        latency = _check_failsafe(trace, trace.fault_t_s, envelope, violations)
        return EnvelopeResult(
            scenario=trace.scenario,
            passed=not violations,
            violations=tuple(violations),
            deadline_misses=deadline_misses,
            failsafe_latency_ticks=latency,
        )

    rise = _rise_time(trace.samples, envelope.target_rad)
    if rise is None:
        violations.append("position never reached 90% of target")
    elif rise > envelope.max_rise_time_s:
        violations.append(f"rise time {rise:.4f} s exceeds limit {envelope.max_rise_time_s:.4f} s")

    settling = _settling_time(trace.samples, envelope.target_rad, envelope.settling_band_fraction)
    if settling is None:
        violations.append("position did not settle inside the 2% band by end of trace")
    elif settling > envelope.max_settling_time_s:
        violations.append(
            f"settling time {settling:.4f} s exceeds limit {envelope.max_settling_time_s:.4f} s"
        )

    overshoot = _overshoot_pct(trace.samples, envelope.target_rad)
    if overshoot is None:
        violations.append("position peak is not finite")
    elif overshoot > envelope.max_overshoot_pct:
        violations.append(
            f"overshoot {overshoot:.2f}% exceeds limit {envelope.max_overshoot_pct:.2f}%"
        )

    ss_error = _steady_state_error(trace.samples, envelope.target_rad)
    if ss_error is None:
        violations.append("steady-state position is not finite")
    elif ss_error > envelope.max_steady_state_error_rad:
        violations.append(
            f"steady-state error {ss_error:.5f} rad exceeds limit "
            f"{envelope.max_steady_state_error_rad:.5f} rad"
        )

    if deadline_misses > envelope.max_deadline_misses:
        violations.append(
            f"deadline misses {deadline_misses} exceeds limit {envelope.max_deadline_misses}"
        )
    if any(sample.state == STATE_FAULT_SAFE_BRAKE for sample in trace.samples):
        violations.append("unexpected FAULT_SAFE_BRAKE in a healthy scenario")

    return EnvelopeResult(
        scenario=trace.scenario,
        passed=not violations,
        violations=tuple(violations),
        rise_time_s=rise,
        settling_time_s=settling,
        overshoot_pct=overshoot,
        steady_state_error_rad=ss_error,
        deadline_misses=deadline_misses,
    )


def _crossing_time(samples: tuple[TelemetrySample, ...], threshold: float) -> float | None:
    """First time theta crosses threshold, linearly interpolated between samples."""
    previous = samples[0]
    if previous.theta_rad >= threshold:
        return previous.t_s
    for sample in samples[1:]:
        if sample.theta_rad >= threshold:
            span = sample.theta_rad - previous.theta_rad
            if span <= 0.0:
                return sample.t_s
            fraction = (threshold - previous.theta_rad) / span
            return previous.t_s + fraction * (sample.t_s - previous.t_s)
        previous = sample
    return None


def _rise_time(samples: tuple[TelemetrySample, ...], target: float) -> float | None:
    low = _crossing_time(samples, RISE_LOW_FRACTION * target)
    high = _crossing_time(samples, RISE_HIGH_FRACTION * target)
    if low is None or high is None:
        return None
    return high - low


def _settling_time(
    samples: tuple[TelemetrySample, ...], target: float, band_fraction: float
) -> float | None:
    """Time of the last excursion outside the settling band.

    Returns 0.0 when the trace never leaves the band, and None when the trace
    ends outside the band (never settled).
    """
    band = band_fraction * abs(target)
    last_out: float | None = None
    for sample in samples:
        if not math.isfinite(sample.theta_rad) or abs(sample.theta_rad - target) > band:
            last_out = sample.t_s
    if last_out is None:
        return 0.0
    if last_out >= samples[-1].t_s:
        return None
    return last_out


def _overshoot_pct(samples: tuple[TelemetrySample, ...], target: float) -> float | None:
    peak = max(sample.theta_rad for sample in samples)
    if not math.isfinite(peak):
        return None
    return max(0.0, (peak - target) / abs(target) * 100.0)


def _steady_state_error(samples: tuple[TelemetrySample, ...], target: float) -> float | None:
    tail = samples[-max(1, len(samples) // 10) :]
    values = [sample.theta_rad for sample in tail]
    if not all(math.isfinite(value) for value in values):
        return None
    mean = sum(values) / len(values)
    return abs(target - mean)


def _check_failsafe(
    trace: SimulationTrace,
    fault_t_s: float | None,
    envelope: ControlEnvelope,
    violations: list[str],
) -> float | None:
    """Verify the brake engages within the latency budget and stays latched."""
    if fault_t_s is None:
        violations.append(
            f"{trace.scenario.value} injects a fault but the trace recorded no fault "
            "detection (the watchdog never braked)"
        )
        return None
    brake_index = -1
    for index, sample in enumerate(trace.samples):
        if sample.state == STATE_FAULT_SAFE_BRAKE:
            brake_index = index
            break
    if brake_index < 0:
        violations.append("watchdog never entered FAULT_SAFE_BRAKE after the injected fault")
        return None
    brake = trace.samples[brake_index]
    latency = (brake.t_s - fault_t_s) / trace.control_period_s
    if latency < -_LATENCY_EPSILON_TICKS:
        violations.append("FAULT_SAFE_BRAKE precedes the recorded fault detection time")
    latency = max(0.0, latency)
    if latency > envelope.max_failsafe_latency_ticks + _LATENCY_EPSILON_TICKS:
        violations.append(
            f"fail-safe transition latency {latency:.3f} ticks exceeds limit "
            f"{envelope.max_failsafe_latency_ticks:.3f} ticks"
        )
    if brake.torque_nm != 0.0:
        violations.append(f"torque at brake entry is {brake.torque_nm:.6f} Nm, expected 0.0")
    for sample in trace.samples[brake_index:]:
        if sample.state != STATE_FAULT_SAFE_BRAKE or sample.torque_nm != 0.0:
            violations.append(
                "fail-safe brake is not latched (state or torque changed after brake)"
            )
            break
    return latency
