"""Unit tests for the CLI edge using a fake SimulatorRunnerPort (no I/O)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from qnx_servort import cli
from qnx_servort.core.models import (
    ALL_SCENARIOS,
    STATE_FAULT_SAFE_BRAKE,
    ScenarioName,
    SimulationTrace,
    TelemetrySample,
)
from qnx_servort.errors import ExecutionError

MakeSample = Callable[..., TelemetrySample]
MakeTrace = Callable[..., SimulationTrace]


class FakeRunner:
    """In-memory SimulatorRunnerPort serving canned traces per scenario."""

    def __init__(self, traces: dict[str, SimulationTrace]) -> None:
        self._traces = traces
        self.requested: list[str] = []

    def run_scenario(self, scenario: str) -> SimulationTrace:
        self.requested.append(scenario)
        if scenario not in self._traces:
            raise ExecutionError(f"no fake trace for scenario {scenario!r}")
        return self._traces[scenario]


def _healthy_trace(
    make_sample: MakeSample, make_trace: MakeTrace, scenario: ScenarioName
) -> SimulationTrace:
    samples = [make_sample(t_s=i * 0.01, theta_rad=min(1.0, i * 0.01 / 0.3)) for i in range(101)]
    return make_trace(samples, scenario=scenario)


def _fault_trace(
    make_sample: MakeSample, make_trace: MakeTrace, scenario: ScenarioName
) -> SimulationTrace:
    samples = [make_sample(t_s=i * 0.001, theta_rad=0.5, torque_nm=0.1) for i in range(300)]
    samples.extend(
        make_sample(t_s=i * 0.001, theta_rad=0.5, torque_nm=0.0, state=STATE_FAULT_SAFE_BRAKE)
        for i in range(300, 320)
    )
    return make_trace(samples, scenario=scenario, fault_t_s=0.300)


def _all_traces(make_sample: MakeSample, make_trace: MakeTrace) -> dict[str, SimulationTrace]:
    traces: dict[str, SimulationTrace] = {}
    for scenario in ALL_SCENARIOS:
        if scenario in (ScenarioName.STEP_RESPONSE, ScenarioName.LOAD_DISTURBANCE):
            traces[scenario.value] = _healthy_trace(make_sample, make_trace, scenario)
        else:
            traces[scenario.value] = _fault_trace(make_sample, make_trace, scenario)
    return traces


@pytest.fixture
def fake_runner(
    monkeypatch: pytest.MonkeyPatch,
    make_sample: MakeSample,
    make_trace: MakeTrace,
) -> FakeRunner:
    runner = FakeRunner(_all_traces(make_sample, make_trace))

    def factory(bin_path: str | None = None) -> FakeRunner:
        return runner

    monkeypatch.setattr(cli, "NativeSimulatorRunner", factory)
    return runner


def test_verify_all_scenarios_passes_with_fake_runner(
    fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = cli.main(["verify", "--scenario", "all"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "5/5 scenarios passed" in captured.out
    assert captured.err == ""
    assert len(fake_runner.requested) == 5


def test_verify_single_scenario_runs_only_that_scenario(
    fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = cli.main(["verify", "--scenario", "step_response"])
    assert exit_code == 0
    assert "1/1 scenarios passed" in capsys.readouterr().out
    assert fake_runner.requested == ["step_response"]


def test_verify_reports_violation_and_exits_one(
    monkeypatch: pytest.MonkeyPatch,
    make_sample: MakeSample,
    make_trace: MakeTrace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    samples = [
        make_sample(t_s=i * 0.1, theta_rad=theta)
        for i, theta in enumerate([0.0, 0.6, 1.15, 1.0, 1.0, 1.0])
    ]
    trace = make_trace(samples)
    runner = FakeRunner({"step_response": trace})

    def factory(bin_path: str | None = None) -> FakeRunner:
        return runner

    monkeypatch.setattr(cli, "NativeSimulatorRunner", factory)
    exit_code = cli.main(["verify", "--scenario", "step_response"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "step_response: FAIL" in captured.out
    assert "overshoot" in captured.out


def test_verify_json_output_is_machine_readable(
    fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = cli.main(["verify", "--scenario", "all", "--json"])
    assert exit_code == 0
    payload = cast(dict[str, object], json.loads(capsys.readouterr().out))
    assert payload["passed"] is True
    results = payload["results"]
    assert isinstance(results, list)
    assert len(cast(list[object], results)) == 5


def test_verify_runner_error_exits_one_with_stderr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken_runner(bin_path: str | None = None) -> FakeRunner:
        raise ExecutionError("host_sim_cli binary not found")

    monkeypatch.setattr(cli, "NativeSimulatorRunner", broken_runner)
    exit_code = cli.main(["verify"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "error: host_sim_cli binary not found" in captured.err


def test_verify_negative_overshoot_limit_exits_one(
    fake_runner: FakeRunner, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = cli.main(["verify", "--max-overshoot-pct", "-5"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "error:" in captured.err


def test_verify_bin_flag_is_forwarded_to_runner(
    monkeypatch: pytest.MonkeyPatch,
    make_sample: MakeSample,
    make_trace: MakeTrace,
) -> None:
    seen: list[str | None] = []
    runner = FakeRunner(_all_traces(make_sample, make_trace))

    def factory(bin_path: str | None = None) -> FakeRunner:
        seen.append(bin_path)
        return runner

    monkeypatch.setattr(cli, "NativeSimulatorRunner", factory)
    exit_code = cli.main(["verify", "--bin", "Z:/custom/host_sim_cli.exe"])
    assert exit_code == 0
    assert seen == ["Z:/custom/host_sim_cli.exe"]


def test_analyze_trace_passes_on_recorded_healthy_trace(
    monkeypatch: pytest.MonkeyPatch,
    make_sample: MakeSample,
    make_trace: MakeTrace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    trace = _healthy_trace(make_sample, make_trace, ScenarioName.STEP_RESPONSE)

    def loader(path: Path) -> SimulationTrace:
        return trace

    monkeypatch.setattr(cli, "load_trace_file", loader)
    exit_code = cli.main(["analyze-trace", "recorded.json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "step_response: PASS" in captured.out


def test_analyze_trace_violation_exits_one(
    monkeypatch: pytest.MonkeyPatch,
    make_sample: MakeSample,
    make_trace: MakeTrace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    samples = [make_sample(t_s=i * 0.1, theta_rad=1.5) for i in range(10)]
    trace = make_trace(samples)

    def loader(path: Path) -> SimulationTrace:
        return trace

    monkeypatch.setattr(cli, "load_trace_file", loader)
    exit_code = cli.main(["analyze-trace", "recorded.json"])
    assert exit_code == 1
    assert "FAIL" in capsys.readouterr().out


def test_analyze_trace_unreadable_file_exits_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken_loader(path: Path) -> SimulationTrace:
        raise ExecutionError(f"cannot read trace file {path}")

    monkeypatch.setattr(cli, "load_trace_file", broken_loader)
    exit_code = cli.main(["analyze-trace", "missing.json"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "error:" in captured.err


def test_unknown_log_level_reports_error_on_stderr_and_returns_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("APP_LOG_LEVEL", "chatty")

    exit_code = cli.main(["verify", "--scenario", "all"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "error: APP_LOG_LEVEL must be one of" in captured.err
