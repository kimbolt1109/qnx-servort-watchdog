"""Unit tests for the pure envelope evaluator: metrics and fail-safe timing."""

from collections.abc import Callable

import pytest

from qnx_servort.core.metrics import evaluate_trace
from qnx_servort.core.models import (
    STATE_ACTIVE,
    STATE_FAULT_SAFE_BRAKE,
    ControlEnvelope,
    ScenarioName,
    SimulationTrace,
    TelemetrySample,
)
from qnx_servort.errors import ValidationError

MakeSample = Callable[..., TelemetrySample]
MakeTrace = Callable[..., SimulationTrace]


def _assert_close(actual: float | None, expected: float, tolerance: float = 1e-9) -> None:
    assert actual is not None
    assert abs(actual - expected) <= tolerance, f"{actual} != {expected}"


def _ramp_trace(make_sample: MakeSample, make_trace: MakeTrace) -> SimulationTrace:
    """Linear 0 -> 1 rad ramp over 1 s at 10 ms ticks (rise time exactly 0.8 s)."""
    samples = [make_sample(t_s=i * 0.01, theta_rad=i / 100.0) for i in range(101)]
    return make_trace(samples)


def _fault_trace(
    make_sample: MakeSample,
    make_trace: MakeTrace,
    brake_t_s: float,
    brake_torque_nm: float = 0.0,
    scenario: ScenarioName = ScenarioName.DEADLINE_OVERRUN,
) -> SimulationTrace:
    samples = [make_sample(t_s=i * 0.001, theta_rad=0.5, torque_nm=0.1) for i in range(300)]
    brake_tick = round(brake_t_s * 1000.0)
    samples.extend(
        make_sample(
            t_s=i * 0.001,
            theta_rad=0.5,
            torque_nm=brake_torque_nm,
            state=STATE_FAULT_SAFE_BRAKE,
        )
        for i in range(brake_tick, brake_tick + 20)
    )
    return make_trace(samples, scenario=scenario, fault_t_s=0.300)


def test_rise_time_measures_ten_to_ninety_percent(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    trace = _ramp_trace(make_sample, make_trace)
    result = evaluate_trace(trace, ControlEnvelope(max_rise_time_s=1.0))
    _assert_close(result.rise_time_s, 0.8)


def test_settling_time_is_last_excursion_outside_two_percent_band(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    thetas = [0.0, 0.5, 1.05, 0.99, 1.001, 1.0, 1.0]
    samples = [make_sample(t_s=i * 0.1, theta_rad=theta) for i, theta in enumerate(thetas)]
    trace = make_trace(samples)
    result = evaluate_trace(trace, ControlEnvelope(max_settling_time_s=1.0))
    _assert_close(result.settling_time_s, 0.2)


def test_overshoot_percent_computed_from_peak(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    thetas = [0.0, 0.6, 1.08, 1.0, 1.0, 1.0]
    samples = [make_sample(t_s=i * 0.1, theta_rad=theta) for i, theta in enumerate(thetas)]
    result = evaluate_trace(make_trace(samples), ControlEnvelope())
    _assert_close(result.overshoot_pct, 8.0)


def test_steady_state_error_uses_final_tenth_of_samples(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    samples = [make_sample(t_s=i * 0.01, theta_rad=1.0) for i in range(10)]
    samples.extend(make_sample(t_s=(10 + i) * 0.01, theta_rad=0.985) for i in range(10))
    result = evaluate_trace(make_trace(samples), ControlEnvelope())
    _assert_close(result.steady_state_error_rad, 0.015)


def test_failsafe_latency_zero_ticks_passes(make_sample: MakeSample, make_trace: MakeTrace) -> None:
    trace = _fault_trace(make_sample, make_trace, brake_t_s=0.300)
    result = evaluate_trace(trace, ControlEnvelope())
    assert result.passed
    _assert_close(result.failsafe_latency_ticks, 0.0)
    assert result.violations == ()


def test_failsafe_latency_one_tick_passes(make_sample: MakeSample, make_trace: MakeTrace) -> None:
    trace = _fault_trace(make_sample, make_trace, brake_t_s=0.301)
    result = evaluate_trace(trace, ControlEnvelope())
    assert result.passed
    _assert_close(result.failsafe_latency_ticks, 1.0, tolerance=1e-6)


def test_failsafe_latency_two_ticks_violates(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    trace = _fault_trace(make_sample, make_trace, brake_t_s=0.302)
    result = evaluate_trace(trace, ControlEnvelope())
    assert not result.passed
    _assert_close(result.failsafe_latency_ticks, 2.0, tolerance=1e-6)
    assert any("latency" in violation for violation in result.violations)


def test_nonzero_brake_torque_violates(make_sample: MakeSample, make_trace: MakeTrace) -> None:
    trace = _fault_trace(make_sample, make_trace, brake_t_s=0.300, brake_torque_nm=0.2)
    result = evaluate_trace(trace, ControlEnvelope())
    assert not result.passed
    assert any("torque at brake entry" in violation for violation in result.violations)


def test_missing_brake_violates(make_sample: MakeSample, make_trace: MakeTrace) -> None:
    samples = [make_sample(t_s=i * 0.001, theta_rad=0.5, torque_nm=0.1) for i in range(320)]
    trace = make_trace(samples, scenario=ScenarioName.NAN_SENSOR, fault_t_s=0.300)
    result = evaluate_trace(trace, ControlEnvelope())
    assert not result.passed
    assert any("never entered FAULT_SAFE_BRAKE" in v for v in result.violations)


def test_brake_must_stay_latched(make_sample: MakeSample, make_trace: MakeTrace) -> None:
    samples = [make_sample(t_s=i * 0.001, theta_rad=0.5, torque_nm=0.1) for i in range(300)]
    samples.append(
        make_sample(t_s=0.300, theta_rad=0.5, torque_nm=0.0, state=STATE_FAULT_SAFE_BRAKE)
    )
    samples.append(make_sample(t_s=0.301, theta_rad=0.5, torque_nm=0.1, state=STATE_ACTIVE))
    trace = make_trace(samples, scenario=ScenarioName.DEADLINE_OVERRUN, fault_t_s=0.300)
    result = evaluate_trace(trace, ControlEnvelope())
    assert not result.passed
    assert any("not latched" in violation for violation in result.violations)


def test_deadline_misses_counted_and_violate_on_healthy_trace(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    samples = [make_sample(t_s=i * 0.01, theta_rad=1.0) for i in range(20)]
    samples[5] = make_sample(t_s=0.05, theta_rad=1.0, deadline_miss=True)
    result = evaluate_trace(make_trace(samples), ControlEnvelope())
    assert result.deadline_misses == 1
    assert not result.passed
    assert any("deadline misses" in violation for violation in result.violations)


def test_tight_overshoot_envelope_fails(make_sample: MakeSample, make_trace: MakeTrace) -> None:
    thetas = [0.0, 0.6, 1.05, 1.0, 1.0, 1.0]
    samples = [make_sample(t_s=i * 0.1, theta_rad=theta) for i, theta in enumerate(thetas)]
    result = evaluate_trace(make_trace(samples), ControlEnvelope(max_overshoot_pct=2.0))
    assert not result.passed
    assert any("overshoot" in violation for violation in result.violations)


def test_healthy_step_trace_passes_default_envelope(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    samples: list[TelemetrySample] = []
    for i in range(101):
        t = i * 0.01
        theta = min(1.0, t / 0.3)
        if i == 35:
            theta = 1.03  # small overshoot, back inside the band afterwards
        samples.append(make_sample(t_s=t, theta_rad=theta))
    result = evaluate_trace(make_trace(samples), ControlEnvelope())
    assert result.passed, result.violations
    assert result.rise_time_s is not None and result.rise_time_s < 0.5
    assert result.settling_time_s is not None and result.settling_time_s < 1.2
    _assert_close(result.overshoot_pct, 3.0, tolerance=1e-6)


def test_unexpected_brake_in_healthy_scenario_violates(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    samples = [make_sample(t_s=i * 0.01, theta_rad=1.0) for i in range(10)]
    samples.append(
        make_sample(t_s=0.10, theta_rad=1.0, torque_nm=0.0, state=STATE_FAULT_SAFE_BRAKE)
    )
    result = evaluate_trace(make_trace(samples), ControlEnvelope())
    assert not result.passed
    assert any("unexpected FAULT_SAFE_BRAKE" in v for v in result.violations)


@pytest.mark.parametrize(
    "scenario",
    [
        ScenarioName.DEADLINE_OVERRUN,
        ScenarioName.WATCHDOG_STARVATION,
        ScenarioName.NAN_SENSOR,
    ],
)
def test_fault_scenario_without_recorded_fault_violates(
    make_sample: MakeSample, make_trace: MakeTrace, scenario: ScenarioName
) -> None:
    # A watchdog that never braked produces a healthy-looking trace and no fault_t_s.
    samples = [make_sample(t_s=i * 0.001, theta_rad=1.0, torque_nm=0.1) for i in range(600)]
    result = evaluate_trace(make_trace(samples, scenario=scenario), ControlEnvelope())
    assert not result.passed
    assert result.failsafe_latency_ticks is None
    assert any("the watchdog never braked" in violation for violation in result.violations)


def test_healthy_scenario_that_brakes_violates_even_with_fault_time(
    make_sample: MakeSample, make_trace: MakeTrace
) -> None:
    # A spurious brake mid-step records fault_t_s; it must not be judged as a fault scenario.
    samples = [make_sample(t_s=i * 0.001, theta_rad=i / 1000.0, torque_nm=0.1) for i in range(130)]
    samples.extend(
        make_sample(t_s=i * 0.001, theta_rad=0.13, torque_nm=0.0, state=STATE_FAULT_SAFE_BRAKE)
        for i in range(130, 600)
    )
    trace = make_trace(samples, scenario=ScenarioName.STEP_RESPONSE, fault_t_s=0.130)
    result = evaluate_trace(trace, ControlEnvelope())
    assert not result.passed
    assert any("unexpected FAULT_SAFE_BRAKE" in violation for violation in result.violations)
    assert result.failsafe_latency_ticks is None


def test_never_settling_violates(make_sample: MakeSample, make_trace: MakeTrace) -> None:
    samples = [make_sample(t_s=i * 0.1, theta_rad=1.5) for i in range(10)]
    result = evaluate_trace(make_trace(samples), ControlEnvelope())
    assert not result.passed
    assert result.settling_time_s is None
    assert any("did not settle" in violation for violation in result.violations)


def test_envelope_rejects_negative_limits() -> None:
    with pytest.raises(ValidationError):
        ControlEnvelope(max_overshoot_pct=-1.0)


def test_trace_rejects_empty_samples() -> None:
    with pytest.raises(ValidationError):
        SimulationTrace(scenario=ScenarioName.STEP_RESPONSE, control_period_s=0.001, samples=())
