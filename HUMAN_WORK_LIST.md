# HUMAN_WORK_LIST — steps that need hardware, licenses, or accounts

Section 3 is blocked on hardware this machine does not have. The code/scripts are
ready; each item lists exact resolution steps. Sections 1 and 2 were completed on
2026-12-16 (x86_64 only for section 2).

## 1. QNX SDP 8.0 `qcc` cross-compile (aarch64le + x86_64) — DONE 2026-12-16

QNX SDP 8.0.6 was installed (free non-commercial licence) and the daemon compiles
and links for both targets with zero warnings. Evidence, checksums and the three
build routes (direct `qcc`, `Makefile.qnx`, CMake toolchain) are in
`docs/evidence/QNX_BUILD.md`. The steps below reproduce it. The MSVC host build
and both test suites also ran locally.

1. Install QNX Software Development Platform 8.0 (license required) from
   https://www.qnx.com/getqnx (QNX Everywhere / evaluation license).
2. Source the environment: `source ~/qnx800/qnxsdp-env.sh`
   (sets `QNX_HOST`, `QNX_TARGET`, puts `qcc` on PATH).
3. `bash native/scripts/build_qnx8.sh`
   — builds `native/build/qnx8-aarch64le/qnx_rt_daemon` (Pi 5) and
   `native/build/qnx8-x86_64/qnx_rt_daemon` (QEMU) via
   `native/cmake/qnx8-toolchain.cmake`.
   Alternative without CMake: `make -C native -f Makefile.qnx all`.
4. The daemon source needed no change against the real SDP headers. The first
   real build did find three build-system defects, fixed 2026-12-16: strict
   `-std=c++17` hid `SIGEV_PULSE_INIT`/`clock_gettime` (QNX builds now use
   `-std=gnu++17`), the toolchain file lacked the `.exe` suffix on a Windows host,
   and it never set the QNX archiver. What compiling cannot show, and what is
   still unverified until section 2 or 3 runs:
   - If `slog2info` shows no `servort:` lines, `slog2f(NULL, ...)` has no default
     buffer: add `slog2_register(...)` + `slog2_set_default_buffer(...)` in `main()`.

## 2. QNX Everywhere QEMU boot + smoke test — DONE 2026-12-16 (x86_64, under QEMU)

The daemon was booted and run on QNX 8.0 under QEMU: self-test PASS, control loop `ACTIVE`,
setpoint RPC, and a provoked fault that latches `FAULT_SAFE_BRAKE`. The transcript and the
harness that produced it are in `docs/evidence/QNX_RUN.md` and `docs/evidence/qemu-harness/`.
The steps below are the original manual recipe; `native/scripts/run_qemu.sh` now boots the
image with the layout it really has.

1. Download the QNX 8.0 QEMU image from QNX Everywhere into `~/qnx800-qemu/`
   (expected file: `qnx8-qemu.img`; adjust `QEMU_IMAGE` in
   `native/scripts/run_qemu.sh` if the image ships a different name/layout —
   prefer the image's own `runqemu.sh` if present).
2. Install `qemu-system-x86_64`, `ssh`, `scp` on the host.
3. `QEMU_IMAGE_DIR=~/qnx800-qemu bash native/scripts/run_qemu.sh`
   — boots QNX, waits for sshd on port 2222, scps the daemon, runs
   `/tmp/qnx_rt_daemon --selftest` (expect `selftest: PASS`).
4. Optional interactive check: run `/tmp/qnx_rt_daemon` and send setpoint RPCs
   to the `servort` name-attached channel (`name_open("servort", 0)`, message
   type `_IO_MAX + 1` = set target, `+ 2` = status, `+ 3` = shutdown); watch
   `slog2info` for fault audit.

## 3. Raspberry Pi 5 (QNX 8.0 aarch64le) deployment — UNVERIFIED locally

1. Flash/boot QNX 8.0 for Pi 5 (BSP from QNX Everywhere) on the board.
2. `scp native/build/qnx8-aarch64le/qnx_rt_daemon root@<pi-ip>:/tmp/`
3. `ssh root@<pi-ip> "/tmp/qnx_rt_daemon --selftest"` (expect PASS), then run
   the daemon and verify `slog2info` shows the armed message.
4. Wire a real encoder/motor driver in place of the `PlantModel` stand-in
   inside `control_thread` when hardware is available.

## 4. < 3 minute YouTube demo — TODO (human)

1. Screen-record: `& $ctest --test-dir native/build -C Release --output-on-failure`
   green (bare `ctest` is not on PATH in plain PowerShell on this machine —
   `$ctest` is the VS2022 full-path variable defined at the top of
   `docs/DEMO_SCRIPT.md`; plain `ctest` without `-C Release` also reports
   "Not Run" on the multi-config VS generator), `uv run qnx-servort verify --scenario all`
   green, a tight-envelope failure (`--max-overshoot-pct 0.1`) exiting 1, and
   (if steps 1–3 done) the QEMU `--selftest` PASS + `slog2info` fault audit.
2. Narrate the <= 1-tick fail-safe guarantee and the priority-isolated pulses.
3. Upload to YouTube (unlisted or public), keep under 3 minutes.

## 5. Devpost submission — TODO (human)

1. Create the Devpost entry for the QNX 8.0 Global Hackathon.
2. Link the repo, the YouTube demo, and `docs/CODELAB.md` (Best Codelab bonus).
3. Paste the truthful verification status from README.md (MSVC + Python ran
   locally; QNX cross-compile/QEMU/Pi 5 pending SDP access).

## Wave 11 second-pass verification (2026-12-09)

`docs/DEMO_SCRIPT.md` beats were executed literally on Windows/PowerShell
5.1 (see `scripts/wave11-qnx-backups-smoke.md` in the workspace root for
the per-beat table and the shell-form fixes). The QNX SDP steps above
remain **unverified** — no SDP 8.0 on this machine.

## Wave 13 shell-form pass (2026-12-09, Worker BV)

HWL/README/CODELAB shell snippets audited in PowerShell 5.1: bare
`cmake`/`ctest`, the `ctest`-without-`-C Release` "Not Run" trap, `&&`
chains, and the `>` UTF-16 trace redirect fail literally (evidence:
`scripts/wave13-qnx-shell.md` in the workspace root); the host fences now
use the `$cmake`/`$ctest` full-path forms and `-Encoding ascii`. The QNX
SDP/QEMU/Pi 5 steps above are bash steps for the SDP host/target and
remain **unverified** — parse-reviewed only, not executed here.

## Wave 13 SUBMISSION shell-form pass (2026-12-09, Worker CT)

`SUBMISSION.md` snippets audited in PowerShell 5.1 (evidence:
`scripts/wave13-qnx-subshell.md` in the workspace root): the tight-envelope
flag fragment expanded to the full `uv run qnx-servort verify --scenario
step_response --max-overshoot-pct 0.1` form (executed: exit 1,
`overshoot 0.95% exceeds limit 0.10%`), and the SDP `source`/`bash ...`
inline pair labelled bash on the SDP host. Devpost/push steps were
parse-checked only, never executed; the SDP steps remain
**unverified**.

## Wave 14 README quickstart literal pass (2026-12-09, Worker CX)

`README.md` Quickstart + trace fence executed literally in-tree (evidence:
`scripts/wave14-cx-readme.md` in the workspace root): configure/build/CTest
exit 0, `uv sync` exit 0, verify 5/5 with the documented figures (rise
0.3328 s, settling 0.5500 s, overshoot 0.95%), `--json` and
`--max-overshoot-pct 5` forms exit 0, pytest 54 passed, trace +
`analyze-trace` PASS. The banner now reads 54 tests, matching the run
(the 53-test text seen at wave start was already corrected in-tree at
18:04; no CX edit was needed). SDP/QEMU/Pi 5 steps remain
**unverified**.

## Wave 14 primitive-naming pass (2026-12-09, Worker EA)

`SUBMISSION.md` QNX primitive claims grep-verified against
`native/platform/qnx8/qnx_rt_daemon.cpp` (evidence:
`scripts/wave14-ea-primitives.md` in the workspace root):
`ChannelCreate(_NTO_CHF_FIXED_PRIORITY)`, `TimerCreate` +
`SIGEV_PULSE_INIT` (1 kHz/200 Hz/50 Hz), `MsgReceivePulse`,
`name_attach` RPC, `SCHED_FIFO` 50/10, `slog2f` all present as claimed;
one MISSING clause added naming `ConnectAttach(_NTO_SIDE_CHANNEL)`.
Daemon remains **unverified** (never compiled with `qcc`).

## Wave 14 count-figure sweep (2026-12-09, Worker DY)

`docs/DEMO_SCRIPT.md` spoken gate line corrected 53 -> 54 Python tests
green (current-state figure; the CX note above is a dated run record and
stands). README/SUBMISSION already read 54. Docs only; evidence:
`scripts/wave14-dy-counts.md` at workspace root.

## Wave 14 native-comment audit (2026-12-09, Worker EC)

Native C++ comment claims verified against the code they annotate
(evidence: `scripts/wave14-ec-comments.md` in the workspace root):
one OVERSTATED guarantee fixed in `safety_watchdog.hpp` (comment text
only) - faults latch in the tick their condition is met (deadline
budget / watchdog timeout in `WatchdogConfig`), not unconditionally
same-tick. All other audited claims (daemon pulses/RPC separation/
`slog2f` on transition, PID/plant docs, host-sim scenarios) accurate
as written. Native rebuild/CTest exit 0 (1/1). Daemon remains
**unverified** (never compiled with `qcc`).

## Wave 15 trailing-comment rewordings (2026-12-09, Worker FO)

Per `scripts/wave14-ff-eventbridge.md` §S-a/S-b (evidence:
`scripts/wave15-fo-eventbridge.md` in the workspace root): comment-only
rewordings in `native/core/plant_model.cpp` (semi-implicit Euler stable
at 1 kHz *with the default PlantConfig*) and
`native/core/safety_watchdog.hpp` (`deadline_overrun_budget` faults when
consecutive overruns reach the count, 1 = first overrun brakes;
`watchdog_timeout_ticks` faults when ticks since last pulse exceed the
count, at the assumed 1 kHz tick). Native rebuild/CTest exit 0 (1/1);
Python untouched this wave. Daemon remains **unverified** (never
compiled with `qcc`).
