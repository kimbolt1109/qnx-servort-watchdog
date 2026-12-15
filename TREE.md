# TREE — qnx-servort-watchdog

Generated noise is omitted below: `.venv/`, `dist/`, `__pycache__/`, `.pytest_cache/`,
`.ruff_cache/`, `native/build/` (CMake output), and the committed `uv.lock` lockfile.

```
qnx-servort-watchdog/
├── .env.example                # every env var the code reads (APP_LOG_LEVEL, APP_NATIVE_BIN_PATH)
├── .gitignore                  # ignores .env, .venv/, caches, dist/, native/build/
├── HUMAN_WORK_LIST.md          # QNX SDP cross-compile, QEMU/Pi 5, YouTube demo, Devpost (human steps)
├── LICENSE                     # MIT
├── Makefile                    # six verbs: setup/dev/test/lint/format/build (dev = verify --scenario all)
├── README.md                   # pitch, architecture, MSVC + Python quickstart, truthful verification status
├── TREE.md                     # this file
├── pyproject.toml              # metadata, deps, console script, ALL tool config (ruff/pyright/pytest/hatch)
├── docs/
│   ├── CODELAB.md              # step-by-step tutorial (Best Codelab entry)
│   └── adr/
│       ├── 001-record-architecture-decisions.md
│       └── 002-qnx-native-companion-layout.md   # why native/ exists and how the three layers split
├── native/                     # C++17 companion (see ADR 002)
│   ├── CMakeLists.txt          # servort_core static lib, host_sim_cli, test_servort (CTest), QNX daemon
│   ├── Makefile.qnx            # direct qcc -Vgcc_ntoaarch64le / -Vgcc_ntox86_64 builds (-lslog2 only)
│   ├── cmake/
│   │   └── qnx8-toolchain.cmake    # QNX_ARCH=aarch64le (Pi 5) / x86_64 (QEMU), $ENV{QNX_HOST/TARGET}
│   ├── core/                   # pure ISO C++17: zero OS headers, zero heap in step()
│   │   ├── pid_controller.hpp/.cpp     # cascaded 200 Hz / 1 kHz loops, anti-windup, D-on-measurement LPF
│   │   ├── safety_watchdog.hpp/.cpp    # INIT->ARMED->ACTIVE->FAULT_SAFE_BRAKE, <=1-tick torque gate
│   │   └── plant_model.hpp/.cpp        # BLDC joint: inertia, viscous friction, load disturbance
│   ├── platform/
│   │   ├── host/host_sim_cli.cpp       # deterministic JSON/CSV traces, --scenario/--format
│   │   └── qnx8/qnx_rt_daemon.cpp      # QNX 8.0 daemon: pulses, SCHED_FIFO, RPC, slog2f (#ifdef __QNXNTO__)
│   ├── scripts/
│   │   ├── build_qnx8.sh               # reproducible cross-build for both QNX arches
│   │   └── run_qemu.sh                 # QNX Everywhere QEMU boot, scp deploy, --selftest smoke
│   └── tests/
│       └── test_servort.cpp            # CTest: performance, fail-safe timing, operator-new alloc guard
├── src/
│   └── qnx_servort/
│       ├── __init__.py         # empty by convention
│       ├── __main__.py         # python -m qnx_servort delegates to cli.main()
│       ├── cli.py              # api layer + composition root: verify / analyze-trace, AppError boundary
│       ├── errors.py           # AppError root, ValidationError, ExecutionError
│       ├── settings.py         # ONLY env reader (pydantic-settings, APP_ prefix)
│       ├── core/               # 100% pure domain: no I/O, no subprocess, no config
│       │   ├── __init__.py     # empty by convention
│       │   ├── models.py       # TelemetrySample, SimulationTrace, ControlEnvelope, EnvelopeResult, ScenarioName, FAULT_SCENARIOS
│       │   ├── metrics.py      # evaluate_trace(): rise/settling/overshoot/ss-error/misses/fail-safe latency (dispatches on scenario identity)
│       │   └── ports.py        # SimulatorRunnerPort (Protocol)
│       └── infrastructure/
│           ├── __init__.py     # empty by convention
│           ├── native_runner.py    # finds host_sim_cli, subprocess invocation, ExecutionError on failure
│           └── trace_codec.py      # JSON/file -> SimulationTrace decoding + schema validation
└── tests/
    ├── conftest.py             # shared fixtures: envelope, make_sample, make_trace factories
    ├── unit/                   # no I/O: fakes and synthetic traces only
    │   ├── test_cli.py         # fake SimulatorRunnerPort: exit codes, --json, error boundary
    │   ├── test_metrics.py     # rise/settling/overshoot/ss-error, <=1-tick fail-safe, violations
    │   └── test_native_runner.py   # fake subprocess: parsing, missing binary, timeouts, bad JSON
    └── integration/
        └── test_native_verify.py   # real compiled host_sim_cli: verify exit 0 / tight-envelope exit 1
```
