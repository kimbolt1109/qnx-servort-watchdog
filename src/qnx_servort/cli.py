"""API/entrypoint layer: argument parsing, composition root, and the AppError boundary."""

import argparse
import json
import logging
import sys
from pathlib import Path

from qnx_servort.core.metrics import evaluate_trace
from qnx_servort.core.models import (
    ALL_SCENARIOS,
    ControlEnvelope,
    EnvelopeResult,
    ScenarioName,
)
from qnx_servort.core.ports import SimulatorRunnerPort
from qnx_servort.errors import AppError
from qnx_servort.infrastructure.native_runner import NativeSimulatorRunner
from qnx_servort.infrastructure.trace_codec import load_trace_file
from qnx_servort.settings import load_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qnx-servort",
        description="Verify deterministic servo control and fail-safe watchdog behaviour.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    verify = subparsers.add_parser(
        "verify", help="run native scenarios and check the control envelope"
    )
    verify.add_argument(
        "--scenario",
        choices=[scenario.value for scenario in ALL_SCENARIOS] + ["all"],
        default="all",
        help="scenario to run (default: all)",
    )
    verify.add_argument("--bin", metavar="PATH", default=None, help="path to host_sim_cli")
    verify.add_argument(
        "--max-overshoot-pct",
        type=float,
        default=10.0,
        metavar="PCT",
        help="overshoot limit in percent (default: 10.0)",
    )
    verify.add_argument(
        "--json", action="store_true", dest="as_json", help="emit machine-readable JSON"
    )

    analyze = subparsers.add_parser(
        "analyze-trace", help="evaluate a recorded trace JSON file offline"
    )
    analyze.add_argument("json_file", metavar="JSON_FILE", help="path to a host_sim_cli JSON trace")
    analyze.add_argument(
        "--max-overshoot-pct",
        type=float,
        default=10.0,
        metavar="PCT",
        help="overshoot limit in percent (default: 10.0)",
    )
    analyze.add_argument(
        "--json", action="store_true", dest="as_json", help="emit machine-readable JSON"
    )
    return parser


def _result_payload(result: EnvelopeResult) -> dict[str, object]:
    return {
        "scenario": result.scenario.value,
        "passed": result.passed,
        "rise_time_s": result.rise_time_s,
        "settling_time_s": result.settling_time_s,
        "overshoot_pct": result.overshoot_pct,
        "steady_state_error_rad": result.steady_state_error_rad,
        "deadline_misses": result.deadline_misses,
        "failsafe_latency_ticks": result.failsafe_latency_ticks,
        "violations": list(result.violations),
    }


def _format_result(result: EnvelopeResult) -> str:
    status = "PASS" if result.passed else "FAIL"
    metrics: list[str] = []
    if result.rise_time_s is not None:
        metrics.append(f"rise {result.rise_time_s:.4f} s")
    if result.settling_time_s is not None:
        metrics.append(f"settling {result.settling_time_s:.4f} s")
    if result.overshoot_pct is not None:
        metrics.append(f"overshoot {result.overshoot_pct:.2f}%")
    if result.steady_state_error_rad is not None:
        metrics.append(f"ss_err {result.steady_state_error_rad:.5f} rad")
    metrics.append(f"deadline_misses {result.deadline_misses}")
    if result.failsafe_latency_ticks is not None:
        metrics.append(f"failsafe {result.failsafe_latency_ticks:.3f} ticks")
    lines = [f"{result.scenario.value}: {status} ({', '.join(metrics)})"]
    lines.extend(f"  violation: {violation}" for violation in result.violations)
    return "\n".join(lines)


def _report(results: list[EnvelopeResult], as_json: bool) -> int:
    passed = all(result.passed for result in results)
    if as_json:
        payload: dict[str, object] = {
            "passed": passed,
            "results": [_result_payload(result) for result in results],
        }
        print(json.dumps(payload, indent=2))
    else:
        for result in results:
            print(_format_result(result))
        passed_count = sum(1 for result in results if result.passed)
        print(f"{passed_count}/{len(results)} scenarios passed")
    return 0 if passed else 1


def main(argv: list[str] | None = None) -> int:
    try:
        settings = load_settings()
    except AppError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    logging.basicConfig(level=settings.log_level)
    args = build_parser().parse_args(argv)
    try:
        envelope = ControlEnvelope(max_overshoot_pct=args.max_overshoot_pct)
        if args.command == "verify":
            runner: SimulatorRunnerPort = NativeSimulatorRunner(
                bin_path=args.bin or settings.native_bin_path
            )
            scenarios = ALL_SCENARIOS if args.scenario == "all" else (ScenarioName(args.scenario),)
            results = [
                evaluate_trace(runner.run_scenario(scenario.value), envelope)
                for scenario in scenarios
            ]
        else:
            trace = load_trace_file(Path(args.json_file))
            results = [evaluate_trace(trace, envelope)]
        return _report(results, as_json=args.as_json)
    except AppError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
