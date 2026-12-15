id: qnx-servort-watchdog
title: Deterministic Servo Control and a Priority-Isolated Watchdog on QNX 8.0
summary: Build a cascaded 1 kHz/200 Hz servo controller with a latched one-tick fail-safe brake, verify it on the host, then cross-build a pulse-driven QNX 8.0 Neutrino daemon with qcc.
categories: Robotics, Real-time
tags: intermediate
platforms: QEMU, Raspberry Pi 5
published: 2026-12-15
featured: false
status: published
authors: QNX-ServoRT author
feedback_link: https://github.com/qnx/codelabs/issues

# Codelab: Deterministic Cascaded Servo Control & Priority-Isolated Watchdog on QNX 8.0

**Audience:** embedded/robotics developers curious about QNX 8.0 Neutrino RT
primitives. **Time:** ~45 minutes. **Hardware needed:** none for Parts 1–5
(Windows/Linux host); QNX SDP 8.0 + QEMU or a Pi 5 for Part 6 (optional).

You will build a servo joint controller that must answer two questions every
real-time system lives or dies by:

1. *Does it control well?* — fast rise, < 10% overshoot, 2% settling, disturbance
   rejection.
2. *When something goes wrong, does it stop safely — immediately?* — a missed
   deadline, a starved watchdog, or a NaN encoder must latch a zero-torque brake
   within **one 1 kHz control tick**.

The trick: one pure ISO C++17 core, three execution environments (host
simulator, Python verifier, QNX RT daemon), and deterministic traces that make
every claim testable.

---

## Part 0 — Setup (5 min)

```powershell
git clone "<this-repo-url>"
Set-Location qnx-servort-watchdog
uv sync                      # Python 3.12+, ruff/pyright/pytest
```

(PowerShell 5.1 has no `&&` chain operator; in bash the first two lines are
`git clone "<this-repo-url>" && cd qnx-servort-watchdog`.)

Open a **VS2022 x64 Native Tools shell** (or call
`"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"`).
Part 3 below uses full-path `$cmake`/`$ctest` variables, so plain PowerShell
also works there without the VS shell. On Linux, any GCC ≥ 9 with CMake works
identically.

## Part 1 — The plant and the cascaded loop (10 min)

Read `native/core/plant_model.hpp`. The joint is a rigid inertia with viscous
friction and an external load torque:

```
J * domega/dt = torque - b*omega - load        theta += omega * dt
```

Semi-implicit Euler at a fixed 1 ms tick → bit-for-bit deterministic runs.

Now read `native/core/pid_controller.cpp`. Two loops, two rates:

- **Outer position loop (200 Hz):** `v_set = Kp*e + I - Kd*dtheta_filtered`.
  Derivative acts on *measurement* (not error) so setpoint steps don't kick,
  and a first-order low-pass (`alpha = exp(-2*pi*fc*dt)`) keeps encoder noise
  out of the D term.
- **Inner velocity loop (1 kHz):** `torque = Kp_v*(v_set - omega) + I_v`.
- **Anti-windup back-calculation:** when an output saturates, the integrator is
  bled by `(1/Tt)*(u_sat - u_raw)*dt` — no integral windup, no overshoot storm.
- **Clamps + slew:** velocity and torque are clamped; torque change per tick is
  slew-limited to protect the drivetrain.

**Checkpoint:** every member is a `double`/`int`/`bool`. No `new`, no
`std::vector`, no OS headers — the hot loop is allocation-free by construction
(Part 4 proves it).

## Part 2 — The safety watchdog (10 min)

Read `native/core/safety_watchdog.cpp`. A deterministic state machine:

```
INIT --2 healthy ticks--> ARMED --3 healthy ticks--> ACTIVE
any state --fault--> FAULT_SAFE_BRAKE   (latched forever)
```

Faults, checked in priority order every tick:

| Fault              | Condition                                        |
|--------------------|--------------------------------------------------|
| `EMERGENCY_STOP`   | e-stop input asserted                            |
| `SENSOR_NAN`       | `!std::isfinite(theta)` or `!std::isfinite(omega)` |
| `SENSOR_RANGE`     | theta outside [-3.2, 3.2] rad or |omega| > 25 rad/s |
| `DEADLINE_OVERRUN` | consecutive missed-deadline budget (1) exhausted |
| `WATCHDOG_TIMEOUT` | > 40 ticks since the last 50 Hz watchdog pulse   |

The killer detail is `gate_torque()`: **only `ACTIVE` passes torque**. Every
other state returns exactly `0.0`. Because `update()` latches the brake in the
*same* tick the fault is observed, detection-to-zero-torque latency is
0 ticks — inside the ≤ 1 tick budget with margin.

Note the two-layer watchdog timing: the 50 Hz pulse proves the *system* is
alive; the 40-tick timeout is the *detection* mechanism for starvation. The
≤ 1-tick guarantee applies from detection to brake actuation — that is the
property `fault_t_s` records in the trace schema.

## Part 3 — Build and run the host simulator (5 min)

```powershell
$cmake = 'C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
$ctest = 'C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\ctest.exe'
& $cmake -S native -B native/build -DCMAKE_BUILD_TYPE=Release
& $cmake --build native/build --config Release
& $ctest --test-dir native/build -C Release --output-on-failure
```

`test_servort` asserts: (a) step response settles in the 2% band with < 10%
overshoot; (b) deadline overrun → brake, torque 0.0, ≤ 1 tick; (c) NaN encoder →
immediate brake; (d) pulse starvation → brake at exactly
`last_pulse + timeout + 1`; (e) **zero heap allocations** across 2000 hot-loop
ticks, guarded by a replaced global `operator new` that counts calls and
`abort()`s if anything allocates inside the guarded region.

Run a scenario yourself:

```powershell
& .\native\build\Release\host_sim_cli.exe --scenario step_response --format json | Out-File -Encoding ascii trace.json
& .\native\build\Release\host_sim_cli.exe --scenario nan_sensor --format csv
```

(PowerShell `>` would write UTF-16LE, which `analyze-trace` rejects as
non-UTF-8; `-Encoding ascii` keeps the trace readable — verified
2026-12-09.)

In the `nan_sensor` CSV, watch the `state` column flip to `FAULT_SAFE_BRAKE` at
t = 0.300 s and `torque_nm` stay exactly 0.000000 forever after.

## Part 4 — Verify with the Python CLI (5 min)

```powershell
uv run qnx-servort verify --scenario all
```

Expected tail: `5/5 scenarios passed`, exit code 0. The CLI
(`src/qnx_servort/cli.py`) wires `NativeSimulatorRunner` (the
`SimulatorRunnerPort` implementation) and evaluates each trace with the pure
`core/metrics.py`:

- rise time (10%→90%, interpolated), settling time (last exit from the 2% band),
  overshoot %, steady-state error (mean of the final tenth),
- deadline-miss count,
- fail-safe latency in control ticks, brake torque == 0.0, brake latched.

Now break it on purpose — inject a tight envelope:

```powershell
uv run qnx-servort verify --scenario step_response --max-overshoot-pct 0.1
```

Exit code **1**, with the exact violation printed. This is the acceptance gate
judges can re-run. Offline analysis of any recorded trace:

```powershell
uv run qnx-servort analyze-trace trace.json --json
```

Run the full quality gate (one command per line — PowerShell 5.1 has no
`&&` chain operator):

```powershell
uv run ruff format .
uv run ruff check .
uv run pyright
uv run pytest -v
uv build
```

## Part 5 — How the layers stay honest (5 min)

- `core/` (models, metrics, ports) is 100% pure Python — no I/O, no config.
- `infrastructure/` owns the outside world: locating `host_sim_cli`, subprocess
  invocation, JSON decoding (null theta → NaN, schema validation, monotonic
  timestamps). Errors raise `ExecutionError`, caught only in `cli.main`.
- `settings.py` is the only env reader (`APP_LOG_LEVEL`, `APP_NATIVE_BIN_PATH`).
- Unit tests fake the port and subprocess; integration tests drive the real
  compiled binary end-to-end, asserting exit 0 on pass and exit 1 on a tight
  envelope.

## Part 6 — The QNX 8.0 daemon (optional, needs SDP 8.0)

Read `native/platform/qnx8/qnx_rt_daemon.cpp`. This is where Neutrino shines:

1. `ChannelCreate(_NTO_CHF_FIXED_PRIORITY)` — a pulse-only control channel,
   reached through `ConnectAttach` (a `sigevent` needs a *connection* id). The
   setpoint RPC lives on its own `name_attach("servort")` channel, so RPC
   traffic can never steal a timer pulse from the control loop.
2. Three `TimerCreate(CLOCK_MONOTONIC, &sigev)` timers with `SIGEV_PULSE_INIT`:
   1 kHz inner, 200 Hz outer, 50 Hz watchdog. Pulses carry priority, so a
   starving low-priority task can never delay the control tick.
3. Control thread at `SCHED_FIFO` priority 50 blocks in `MsgReceivePulse`;
   RPC thread at priority 10 blocks in `MsgReceive` and answers setpoint
   requests with `MsgReply`. Priority separation is the watchdog's *system*
   guarantee; the core's timeout is its *logical* guarantee.
4. Every `FAULT_SAFE_BRAKE` transition is audit-logged with `slog2f`
   (`slog2info` on target shows the fault code and frozen theta).

Build and boot (exact steps in `HUMAN_WORK_LIST.md`):

```bash
source ~/qnx800/qnxsdp-env.sh
bash native/scripts/build_qnx8.sh        # qcc aarch64le (Pi 5) + x86_64 (QEMU)
QEMU_IMAGE_DIR=~/qnx800-qemu bash native/scripts/run_qemu.sh
# -> scp's the daemon and runs: /tmp/qnx_rt_daemon --selftest  => PASS
```

**Truthful status:** the daemon cross-compiles with QNX SDP 8.0.6 for aarch64le
and x86_64 (`docs/evidence/QNX_BUILD.md`) and runs on QNX 8.0 under QEMU
(`docs/evidence/QNX_RUN.md`, via a rebuilt boot image rather than the ssh flow above).
The Pi 5 run is *not verified*; Parts 0–5 all ran locally.

## Exercises

1. Loosen `torque_slew_nm_per_s` to 100 in `CascadeConfig` — re-run verify and
   watch rise time violate the envelope. Which metric moves first?
2. Set `deadline_overrun_budget = 3` and inject three consecutive overruns in a
   new scenario. Does the brake still land within 1 tick of *detection*?
3. Add a `sensor_disconnect` scenario (theta frozen for 100 ticks). What new
   watchdog check would detect it, and where does `fault_t_s` belong?

## Wrap-up

You built a control stack where every safety claim is a re-runnable test:
allocation-free hot loops, ≤ 1-tick fail-safe braking, and priority-isolated
pulses on QNX 8.0 — with a host simulator that lets anyone verify it without
hardware. That determinism is the whole point of RTOS engineering.
