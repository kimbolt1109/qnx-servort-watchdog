# 002. QNX native companion layout

Date: 2026-12-04
Status: accepted

## Context

The hackathon brief targets QNX 8.0 real-time servo control with a
priority-isolated safety watchdog. Real-time guarantees (pulse-driven 1 kHz
ticks, `SCHED_FIFO` priority separation, zero-allocation hot loops) cannot be
expressed in Python, but the development machine has no QNX SDP 8.0 installed,
and judges must be able to verify the control and safety behaviour without QNX
hardware. We need one control/safety implementation that is simultaneously:
authentic on QNX, runnable and testable on a Windows/Linux host, and checkable
by the Python CLI.

## Decision

Adopt a native C++17 companion under `native/` with a strict three-way split:

1. `native/core/` — pure ISO C++17 (`pid_controller`, `safety_watchdog`,
   `plant_model`). Zero OS headers, zero heap allocations inside `step()` /
   `update()` (enforced by a CTest with a custom global `operator new` counter
   guard that aborts on any hot-loop allocation). All tuning lives in
   `constexpr` default configs in the headers.
2. `native/platform/host/host_sim_cli.cpp` — portable host executable that runs
   the core deterministically (fixed 1 kHz tick, no clocks, no randomness) and
   emits JSON/CSV telemetry for five scenarios. This is the oracle the Python
   verifier consumes via `SimulatorRunnerPort`.
3. `native/platform/qnx8/qnx_rt_daemon.cpp` — the authentic QNX 8.0 daemon,
   guarded by `#ifdef __QNXNTO__`: `ChannelCreate(_NTO_CHF_FIXED_PRIORITY)`
   (pulse-only control channel, reached via `ConnectAttach`),
   three `TimerCreate(CLOCK_MONOTONIC, &sigev)` pulse timers (1 kHz inner,
   200 Hz outer, 50 Hz watchdog), `MsgReceivePulse` control loop,
   `MsgReceive`/`MsgReply` setpoint RPC on a separate `name_attach("servort")`
   channel served by a lower `SCHED_FIFO` priority thread (so RPC traffic can
   never steal a timer pulse), and `slog2f` fault audit logging. The plant model stands in for encoder/
   motor hardware until a real driver is wired (HUMAN_WORK_LIST.md).

Cross-compilation uses `native/cmake/qnx8-toolchain.cmake`
(`QNX_ARCH=aarch64le` for Pi 5, `x86_64` for QNX Everywhere QEMU, referencing
`$ENV{QNX_HOST}` / `$ENV{QNX_TARGET}`) or `native/Makefile.qnx`
(`qcc -Vgcc_ntoaarch64le` / `-Vgcc_ntox86_64`). QNX keeps pthread/rt/dl inside
libc, so we never pass `-lpthread`/`-lrt`/`-ldl`; the only extra target library
is `-lslog2`.

The Python package keeps its Fable5 layering: `core/` stays 100% pure (models,
metrics, ports); `infrastructure/native_runner.py` implements the port by
locating and invoking the compiled binary and decoding its JSON; `cli.py` is
the composition root. `fault_t_s` in the trace schema is the fault *detection*
instant (injection tick for overrun/NaN; watchdog timeout expiry for pulse
starvation), so the <= 1-tick fail-safe budget measures detection-to-brake
actuation, which is the property the watchdog actually guarantees.

## Consequences

- One source of truth for control and safety logic; host CTest, Python
  envelope checks, and the QNX daemon all exercise the identical core.
- Deterministic traces make the Python tests reproducible and let judges
  verify behaviour with zero QNX hardware.
- The QNX daemon and cross-build scripts are written but unverified locally
  (no SDP 8.0); they are tracked as human work with exact reproducible steps.
- Adding a scenario means touching the native spec table and the Python
  `ScenarioName` enum together; the decoder rejects unknown scenarios, so the
  two cannot drift silently.
