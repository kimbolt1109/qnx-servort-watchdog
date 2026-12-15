"""End-to-end tests against the real compiled native host_sim_cli binary."""

import subprocess
import sys
from pathlib import Path

import pytest

from qnx_servort import cli
from qnx_servort.core.metrics import evaluate_trace
from qnx_servort.core.models import ControlEnvelope
from qnx_servort.errors import ExecutionError
from qnx_servort.infrastructure.native_runner import NativeSimulatorRunner, find_native_binary

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def native_bin() -> Path:
    try:
        return find_native_binary()
    except ExecutionError:
        pytest.skip("native host_sim_cli not built; run cmake --build native/build first")


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "qnx_servort", *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=PROJECT_ROOT,
        timeout=120,
    )


def test_verify_all_scenarios_passes(native_bin: Path) -> None:
    completed = _run_cli("verify", "--scenario", "all", "--bin", str(native_bin))
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "5/5 scenarios passed" in completed.stdout


def test_verify_in_process_passes(native_bin: Path, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = cli.main(["verify", "--scenario", "all", "--bin", str(native_bin)])
    assert exit_code == 0
    assert "5/5 scenarios passed" in capsys.readouterr().out


def test_verify_tight_envelope_exits_one(native_bin: Path) -> None:
    runner = NativeSimulatorRunner(bin_path=str(native_bin))
    baseline = evaluate_trace(runner.run_scenario("step_response"), ControlEnvelope())
    assert baseline.passed, baseline.violations
    assert baseline.overshoot_pct is not None and baseline.overshoot_pct > 0.0
    tight_limit = baseline.overshoot_pct / 2.0
    completed = _run_cli(
        "verify",
        "--scenario",
        "step_response",
        "--bin",
        str(native_bin),
        "--max-overshoot-pct",
        str(tight_limit),
    )
    assert completed.returncode == 1
    assert "overshoot" in completed.stdout


def test_fault_scenarios_brake_within_one_tick(native_bin: Path) -> None:
    for scenario in ("deadline_overrun", "watchdog_starvation", "nan_sensor"):
        completed = _run_cli("verify", "--scenario", scenario, "--bin", str(native_bin), "--json")
        assert completed.returncode == 0, f"{scenario}: {completed.stdout}{completed.stderr}"


def test_analyze_trace_roundtrip(native_bin: Path, tmp_path: Path) -> None:
    recorded = subprocess.run(
        [str(native_bin), "--scenario", "load_disturbance", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert recorded.returncode == 0
    trace_file = tmp_path / "trace.json"
    trace_file.write_text(recorded.stdout, encoding="utf-8")
    completed = _run_cli("analyze-trace", str(trace_file))
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "load_disturbance: PASS" in completed.stdout


def test_csv_format_smoke(native_bin: Path) -> None:
    completed = subprocess.run(
        [str(native_bin), "--scenario", "step_response", "--format", "csv"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert completed.returncode == 0
    assert completed.stdout.startswith("# scenario=step_response")
    assert "t_s,theta_rad,omega_rad_s,torque_nm,state" in completed.stdout
