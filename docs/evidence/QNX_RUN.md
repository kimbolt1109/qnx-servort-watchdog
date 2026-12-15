# ServoRT running on QNX 8.0 (QEMU)

Run on 2026-12-16 (KST). This page records what ran, how, what it showed and what it does not show.
The raw transcript is `qnx-run-servort.txt`.

## What ran

| Item | Value |
| --- | --- |
| Guest | QNX Neutrino 8.0.0, x86_64 (`uname -a`: `QNX qnxqemu 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64`), from the QNX SDP 8.0 Quick Start Target Image for QEMU |
| Emulator | QEMU 11.1 on Windows 11, software emulation (TCG), 1 CPU, 1.5 GB RAM, `-icount shift=1,sleep=off` |
| Programs | `qnx_rt_daemon` and `servort_ctl`, x86_64, built by `build_qnx8.cmd` with the QNX SDP 8.0.6 `qcc` (checksums in `SHA256SUMS.txt`); the daemon source is unchanged |
| How they got in | embedded in a private copy of the boot image, see `qemu-harness/README.md` (`mkifs` strips symbols, so the guest copies are smaller than the files in `native/build`) |

## What it showed

| Step | Command in the guest | Result |
| --- | --- | --- |
| Self-test | `qnx_rt_daemon --selftest` | `selftest: PASS theta=1.008189 rad error=0.008189 rad`; `slog2info` shows the `servort` audit line |
| Run the daemon | `qnx_rt_daemon &` | `slog2info`: `servort: daemon armed, chid=1 target=1.000 rad` |
| Threads | `pidin -p qnx_rt_daemon` | control thread `50f RECEIVE` (SCHED_FIFO 50, waiting for pulses) and RPC thread `10f RECEIVE` (SCHED_FIFO 10) |
| Control loop | `servort_ctl status` (4 times, 1 s apart) | `state=ACTIVE`, theta 1.0008 to 1.0037 rad against the 1.0 rad target |
| Setpoint RPC | `servort_ctl target 0.5`, 2 s later `status` | theta 0.491149 rad, still `ACTIVE` |
| Provoked fault | `on -p 60f ksh -c '<busy loop>'` starves the control thread | `status`: `state=FAULT_SAFE_BRAKE torque_nm=0.000000`; `slog2info`: `servort: FAULT_SAFE_BRAKE fault_code=1 theta=0.492857 torque=0.0` (`fault_code=1` is `DEADLINE_OVERRUN`) |
| Latch | `servort_ctl target 1.0`, then `status` | still `FAULT_SAFE_BRAKE`, torque 0.0 |
| Shutdown | `servort_ctl shutdown` | reply `status=0`; `pidin -p qnx_rt_daemon` lists nothing |

## Why `-icount`

In software emulation the guest's 1 kHz timer pulses jitter by more than the daemon's 1.5 ms
deadline, so with a wall-clock-aligned clock the watchdog brakes a few milliseconds after the daemon
starts (`qnx-run-servort-wallclock-time.txt`: `FAULT_SAFE_BRAKE fault_code=1 theta=0.000000`). That is
the watchdog doing its job, but it hides the control loop. `-icount shift=1,sleep=off` makes the guest
clock deterministic, which lets the loop run.

## What this does not show

- Real-time behaviour on real hardware: the timings above are emulated, so there are no jitter or
  latency figures for a Raspberry Pi 5 or a physical x86 board. Nothing here supports a claim about the
  1 kHz loop's timing, or about the brake landing within one tick, on a real CPU.
- The aarch64le build: it compiles and links (see `QNX_BUILD.md`) but has not been run.
- A real encoder or motor driver: the daemon still uses the simulated plant.
