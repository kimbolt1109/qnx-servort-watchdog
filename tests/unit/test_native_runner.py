"""Unit tests for the native runner and trace codec using fakes (no execution)."""

import math
import subprocess
from pathlib import Path

import pytest

from qnx_servort.core.models import ScenarioName
from qnx_servort.errors import ExecutionError, ValidationError
from qnx_servort.infrastructure import native_runner
from qnx_servort.infrastructure.native_runner import NativeSimulatorRunner
from qnx_servort.infrastructure.trace_codec import decode_trace, load_trace_file

VALID_TRACE_JSON = (
    '{"scenario":"step_response","control_period_s":0.001,"fault_t_s":null,'
    '"samples":[{"t_s":0.0,"theta_rad":0.0,"omega_rad_s":0.0,"torque_nm":0.0,'
    '"state":"ACTIVE","deadline_miss":false,"watchdog_miss":false}]}'
)


def _completed(
    stdout: str, returncode: int = 0, stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["host_sim_cli"], returncode=returncode, stdout=stdout, stderr=stderr
    )


@pytest.fixture
def fake_binary(monkeypatch: pytest.MonkeyPatch) -> Path:
    path = Path("fake/build/host_sim_cli.exe")

    def resolver(explicit_path: str | None = None) -> Path:
        return path

    monkeypatch.setattr(native_runner, "find_native_binary", resolver)
    return path


def test_unknown_scenario_raises_validation_error() -> None:
    runner = NativeSimulatorRunner()
    with pytest.raises(ValidationError, match="unknown scenario"):
        runner.run_scenario("warp_drive")


def test_missing_explicit_binary_raises_execution_error() -> None:
    runner = NativeSimulatorRunner(bin_path="Z:/definitely/missing/host_sim_cli.exe")
    with pytest.raises(ExecutionError, match="not found"):
        runner.run_scenario("step_response")


def test_valid_json_parses_into_trace(fake_binary: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.append(command)
        return _completed(VALID_TRACE_JSON)

    monkeypatch.setattr(native_runner.subprocess, "run", fake_run)
    trace = NativeSimulatorRunner().run_scenario("step_response")
    assert trace.scenario is ScenarioName.STEP_RESPONSE
    assert abs(trace.control_period_s - 0.001) <= 1e-12
    assert trace.fault_t_s is None
    assert len(trace.samples) == 1
    assert captured == [[str(fake_binary), "--scenario", "step_response", "--format", "json"]]


def test_bad_json_raises_execution_error(
    fake_binary: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return _completed("this is not json")

    monkeypatch.setattr(native_runner.subprocess, "run", fake_run)
    with pytest.raises(ExecutionError, match="not valid JSON"):
        NativeSimulatorRunner().run_scenario("step_response")


def test_nonzero_exit_raises_execution_error(
    fake_binary: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return _completed("", returncode=2, stderr="unknown scenario")

    monkeypatch.setattr(native_runner.subprocess, "run", fake_run)
    with pytest.raises(ExecutionError, match="unknown scenario"):
        NativeSimulatorRunner().run_scenario("step_response")


def test_timeout_raises_execution_error(fake_binary: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd=command, timeout=60.0)

    monkeypatch.setattr(native_runner.subprocess, "run", fake_run)
    with pytest.raises(ExecutionError, match="timed out"):
        NativeSimulatorRunner().run_scenario("step_response")


def test_null_theta_decodes_as_nan() -> None:
    text = VALID_TRACE_JSON.replace('"theta_rad":0.0', '"theta_rad":null')
    trace = decode_trace(text)
    assert math.isnan(trace.samples[0].theta_rad)


def test_non_utf8_trace_file_raises_execution_error(tmp_path: Path) -> None:
    path = tmp_path / "trace.json"
    path.write_bytes(VALID_TRACE_JSON.encode("utf-16"))
    with pytest.raises(ExecutionError, match="not valid UTF-8"):
        load_trace_file(path)


def test_missing_required_field_raises_execution_error() -> None:
    with pytest.raises(ExecutionError, match="missing required field"):
        decode_trace('{"scenario":"step_response","control_period_s":0.001}')


def test_unknown_scenario_in_trace_raises_execution_error() -> None:
    text = VALID_TRACE_JSON.replace('"step_response"', '"warp_drive"')
    with pytest.raises(ExecutionError, match="unknown scenario"):
        decode_trace(text)


def test_non_monotonic_sample_times_raise_execution_error() -> None:
    text = (
        '{"scenario":"step_response","control_period_s":0.001,"fault_t_s":null,'
        '"samples":['
        '{"t_s":0.002,"theta_rad":0.0,"omega_rad_s":0.0,"torque_nm":0.0,"state":"ACTIVE"},'
        '{"t_s":0.001,"theta_rad":0.0,"omega_rad_s":0.0,"torque_nm":0.0,"state":"ACTIVE"}]}'
    )
    with pytest.raises(ExecutionError, match="monotonic"):
        decode_trace(text)


def test_find_native_binary_rejects_missing_explicit_path() -> None:
    with pytest.raises(ExecutionError, match="not found"):
        native_runner.find_native_binary("Z:/definitely/missing/host_sim_cli.exe")
