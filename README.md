# QNX-ServoRT — Deterministic Cascaded Servo Control & Priority-Isolated Watchdog

A QNX 8.0 Global Hackathon project: a real-time servo joint controller with a
deterministic safety watchdog, built as a pure ISO C++17 core plus a Python
verification CLI. The same core runs three ways:

1. **Host simulator** (`host_sim_cli`, MSVC/GCC/qcc) — deterministic JSON/CSV
   telemetry traces for five scenarios.
2. **Python verifier** (`qnx-servort`) — checks rise time, 2% settling time,
   overshoot, steady-state error, deadline misses, and the **<= 1 control tick**
   fail-safe brake transition against a control envelope.
3. **QNX 8.0 daemon** (`qnx_rt_daemon`) — pulse-driven RT loops on Neutrino:
   `ChannelCreate(_NTO_CHF_FIXED_PRIORITY)`, `TimerCreate(CLOCK_MONOTONIC)` with
   `SIGEV_PULSE_INIT` (1 kHz inner / 200 Hz outer / 50 Hz watchdog pulses),
   `MsgReceivePulse`/`MsgReceive`/`MsgReply` setpoint RPC, `SCHED_FIFO` priority
   separation, and `slog2f` fault audit logging.

> **Verification status (2026-12-16):** native CTest passes (1/1), the Python
> suite passes (54 tests) and the verifier passes 5/5 scenarios on a Windows
> host. `qnx_rt_daemon` **builds with the real QNX SDP 8.0.6 `qcc`** for aarch64le
> and x86_64 with zero warnings
> ([`docs/evidence/QNX_BUILD.md`](docs/evidence/QNX_BUILD.md)) and **runs on QNX 8.0
> (x86_64, under QEMU emulation)**: the self-test passes, the control loop reaches
> `ACTIVE`, a setpoint sent over the `servort` RPC channel is followed, and a provoked
> deadline overrun latches `FAULT_SAFE_BRAKE` with torque 0.0
> ([`docs/evidence/QNX_RUN.md`](docs/evidence/QNX_RUN.md)). **Not verified:** timing on
> real hardware, and the aarch64le / Raspberry Pi 5 run. See `SUBMISSION.md`.

## Evidence of QNX use (for reviewers)

| What | Where |
|------|-------|
| Fixed-priority pulse channel | `native/platform/qnx8/qnx_rt_daemon.cpp` `run_daemon()`: `ChannelCreate(_NTO_CHF_FIXED_PRIORITY)` + `ConnectAttach(..., _NTO_SIDE_CHANNEL, 0)` |
| Three periodic pulse timers (1 kHz / 200 Hz / 50 Hz) | `create_pulse_timer()`: `SIGEV_PULSE_INIT` + `TimerCreate(CLOCK_MONOTONIC)` + `TimerSettime` with `struct _itimer` |
| Pulse-driven control loop at `SCHED_FIFO` 50 | `control_thread()`: `MsgReceivePulse` on a pulse-only channel |
| Setpoint/status RPC at `SCHED_FIFO` 10, separate channel | `rpc_thread()`: `name_attach("servort")`, `MsgReceive` / `MsgReply` / `MsgError` |
| Fault audit trail | `init_slog2()`: `slog2_register` + `slog2_set_default_buffer`; `slog2f` on every `FAULT_SAFE_BRAKE` transition |
| QNX 8.0 toolchain | `native/cmake/qnx8-toolchain.cmake` (`q++ -Vgcc_ntoaarch64le` / `-Vgcc_ntox86_64`), `native/Makefile.qnx` (`qcc -lang-c++`), `native/scripts/build_qnx8.sh`, `native/scripts/run_qemu.sh` |

Built for: **QNX SDP 8.0**, targets **aarch64le (Raspberry Pi 5)** and
**x86_64 (QNX Everywhere QEMU)**, toolchain **qcc/q++ from SDP 8.0** (GCC
variants `gcc_ntoaarch64le` / `gcc_ntox86_64`). Host side: MSVC 19.44 / CMake
3.31, Python 3.12+ with uv. All code was written during the Submission Period
(November 2 – December 15, 2026).

## Architecture

```
native/core/            pure ISO C++17, zero OS headers, zero heap in step()
  pid_controller        cascaded 200 Hz position / 1 kHz velocity loops,
                        anti-windup back-calculation, derivative-on-measurement
                        low-pass, velocity/torque clamps, torque slew limit
  safety_watchdog       INIT -> ARMED -> ACTIVE -> FAULT_SAFE_BRAKE (latched);
                        deadline overruns, pulse starvation, NaN/range faults,
                        e-stop; torque gated to 0.0 Nm within <= 1 tick
  plant_model           BLDC joint: inertia + viscous friction + load torque
native/platform/host/   host_sim_cli: deterministic scenario traces
native/platform/qnx8/   qnx_rt_daemon: authentic QNX 8.0 RT daemon
src/qnx_servort/        core/ (pure domain) - infrastructure/ (runner, codec) -
                        cli.py (edge + composition root), strict pyright
```

## Quickstart (Windows, VS2022 MSVC)

```powershell
# 1. Native core: configure, build, CTest. Bare cmake/ctest are not on PATH
#    in plain PowerShell on this machine, so use the VS2022 full paths below
#    (a VS2022 x64 shell, or calling vcvars64.bat, also puts the bare names
#    on PATH; default generator: Visual Studio 17 2022, no -G needed)
$cmake = 'C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
$ctest = 'C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\ctest.exe'
& $cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Release
& $cmake --build native/build --config Release
& $ctest --test-dir native/build -C Release --output-on-failure

# 2. Python tooling
uv sync
uv run qnx-servort verify --scenario all
uv run qnx-servort verify --scenario step_response --json
uv run qnx-servort verify --max-overshoot-pct 5
uv run pytest -v
```

`host_sim_cli.exe` lands in `native/build/Release/`; the CLI finds it there
automatically, or via `--bin <path>` / `APP_NATIVE_BIN_PATH`.

### Scenarios

| Scenario              | What it proves                                            |
|-----------------------|-----------------------------------------------------------|
| `step_response`       | 1 rad step: < 10% overshoot, 2% settling, fast rise        |
| `load_disturbance`    | 1.0 Nm load at t=0.5 s rejected back into the 2% band     |
| `deadline_overrun`    | missed 1 kHz deadline -> brake, torque 0.0, <= 1 tick      |
| `watchdog_starvation` | 50 Hz pulses stop -> timeout detection -> brake <= 1 tick |
| `nan_sensor`          | NaN encoder reading -> immediate brake, torque 0.0        |

Record a trace and evaluate it offline:

```powershell
& .\native\build\Release\host_sim_cli.exe --scenario load_disturbance --format json | Out-File -Encoding ascii trace.json
uv run qnx-servort analyze-trace trace.json
```

## QNX 8.0 target (cross-compile + QEMU / Pi 5)

```bash
source ~/qnx800/qnxsdp-env.sh          # QNX SDP 8.0
./native/scripts/build_qnx8.sh         # qcc aarch64le (Pi 5) + x86_64 (QEMU)
QNX_IMAGE_DIR=~/qnx800/images/qemu/qemu/output ./native/scripts/run_qemu.sh   # boots the image; see docs/evidence/QNX_RUN.md
# or without CMake: make -C native -f Makefile.qnx all
```

**Verification status (truthful):** the MSVC C++17 build + CTest suite and the
full Python suite (ruff, pyright strict, pytest, `uv build`) ran locally on
Windows. The QNX `qcc` cross-compile **was run against SDP 8.0.6** for aarch64le
and x86_64 (direct `qcc`, `Makefile.qnx` and the CMake toolchain all build; see
`docs/evidence/QNX_BUILD.md`). The daemon was **booted and run on QNX 8.0 under
QEMU** (x86_64; transcript in `docs/evidence/QNX_RUN.md`, driven by the harness in
`docs/evidence/qemu-harness/`). The Raspberry Pi 5 deployment and real-hardware timing
are **not verified**; the steps are in `native/scripts/` and `HUMAN_WORK_LIST.md`.

## Commands

| Verb     | Runs                                          |
|----------|-----------------------------------------------|
| `setup`  | `uv sync`                                     |
| `dev`    | `uv run qnx-servort verify --scenario all`    |
| `test`   | `uv run pytest`                               |
| `lint`   | `uv run ruff check .; uv run pyright`         |
| `format` | `uv run ruff format .`                        |
| `build`  | `uv build`                                    |

## Docs

- `docs/CODELAB.md` — step-by-step tutorial (Best Codelab entry).
- `docs/adr/002-qnx-native-companion-layout.md` — why the native companion exists.
- `HUMAN_WORK_LIST.md` — hardware/licensed steps a human must run.
- `TREE.md` — annotated directory tree.

MIT licensed — see `LICENSE`.
