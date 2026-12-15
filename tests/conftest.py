"""Shared fixtures: synthetic trace builders for pure unit tests."""

from collections.abc import Callable, Sequence

import pytest

from qnx_servort.core.models import (
    STATE_ACTIVE,
    ControlEnvelope,
    ScenarioName,
    SimulationTrace,
    TelemetrySample,
)


@pytest.fixture
def envelope() -> ControlEnvelope:
    return ControlEnvelope()


@pytest.fixture
def make_sample() -> Callable[..., TelemetrySample]:
    def factory(
        t_s: float,
        theta_rad: float,
        omega_rad_s: float = 0.0,
        torque_nm: float = 0.0,
        state: str = STATE_ACTIVE,
        deadline_miss: bool = False,
        watchdog_miss: bool = False,
    ) -> TelemetrySample:
        return TelemetrySample(
            t_s=t_s,
            theta_rad=theta_rad,
            omega_rad_s=omega_rad_s,
            torque_nm=torque_nm,
            state=state,
            deadline_miss=deadline_miss,
            watchdog_miss=watchdog_miss,
        )

    return factory


@pytest.fixture
def make_trace() -> Callable[..., SimulationTrace]:
    def factory(
        samples: Sequence[TelemetrySample],
        scenario: ScenarioName = ScenarioName.STEP_RESPONSE,
        fault_t_s: float | None = None,
        control_period_s: float = 0.001,
    ) -> SimulationTrace:
        return SimulationTrace(
            scenario=scenario,
            control_period_s=control_period_s,
            samples=tuple(samples),
            fault_t_s=fault_t_s,
        )

    return factory
