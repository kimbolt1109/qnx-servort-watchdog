"""Locate and invoke the compiled native host simulator; parse its JSON trace."""

import logging
import subprocess
from pathlib import Path

from qnx_servort.core.models import ScenarioName, SimulationTrace
from qnx_servort.errors import ExecutionError, ValidationError
from qnx_servort.infrastructure.trace_codec import decode_trace

logger = logging.getLogger(__name__)

_BINARY_NAME = "host_sim_cli"
_TIMEOUT_S = 60.0


def find_native_binary(explicit_path: str | None = None) -> Path:
    """Resolve host_sim_cli from an explicit path or standard native/build locations."""
    if explicit_path is not None:
        candidate = Path(explicit_path)
        if candidate.is_file():
            return candidate
        raise ExecutionError(f"native simulator binary not found at {candidate}")
    project_root = Path(__file__).resolve().parents[3]
    build_dir = project_root / "native" / "build"
    candidates = (
        build_dir / "Release" / f"{_BINARY_NAME}.exe",
        build_dir / f"{_BINARY_NAME}.exe",
        build_dir / "Release" / _BINARY_NAME,
        build_dir / _BINARY_NAME,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise ExecutionError(
        "host_sim_cli binary not found; build native/ with CMake or set APP_NATIVE_BIN_PATH"
    )


class NativeSimulatorRunner:
    """SimulatorRunnerPort implementation backed by the compiled MSVC/qcc binary."""

    def __init__(self, bin_path: str | None = None) -> None:
        self._bin_path = bin_path

    def run_scenario(self, scenario: str) -> SimulationTrace:
        try:
            name = ScenarioName(scenario)
        except ValueError as exc:
            raise ValidationError(f"unknown scenario {scenario!r}") from exc
        binary = find_native_binary(self._bin_path)
        logger.debug("running %s --scenario %s", binary, name.value)
        command = [str(binary), "--scenario", name.value, "--format", "json"]
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True, check=False, timeout=_TIMEOUT_S
            )
        except FileNotFoundError as exc:
            raise ExecutionError(f"cannot execute {binary}: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise ExecutionError(f"{binary} timed out after {_TIMEOUT_S:.0f} s") from exc
        if completed.returncode != 0:
            detail = completed.stderr.strip() or f"exit code {completed.returncode}"
            raise ExecutionError(f"host_sim_cli failed for {name.value}: {detail}")
        return decode_trace(completed.stdout)
