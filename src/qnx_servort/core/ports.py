"""Domain ports: interfaces implemented by infrastructure adapters."""

from typing import Protocol

from qnx_servort.core.models import SimulationTrace


class SimulatorRunnerPort(Protocol):
    """Runs a named deterministic scenario and returns its telemetry trace."""

    def run_scenario(self, scenario: str) -> SimulationTrace: ...
