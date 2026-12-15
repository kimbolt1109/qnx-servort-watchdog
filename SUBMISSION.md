# Submission checklist — QNX-ServoRT (Devpost: qnx.devpost.com)

Second entry of the final plan (2026-12-15; plan kept outside this repo in the
hackathon working folder — earlier this was a backup entry). Deadline: Tue 2026-12-15
14:00 ET = Wed 2026-12-16 04:00 KST. Nothing below has been submitted; the
human presses submit.

## Project identity

- Name: QNX-ServoRT — Deterministic Cascaded Servo Control & Priority-Isolated
  Watchdog (`qnx-servort-watchdog`)
- Category: **Robotics & Medical** ("real-time applications where timing,
  safety, or reliability is critical" — official rules, corrected 2026-12-15).
  Do not present it as a host tool — it is not one. Do not pick Low-level
  Software: the rules define that category as DDK board-support/driver work.
- Bonus to tick: **Best Use of QNX-specific Technologies** (one bonus can be
  won per project; the codelab URL may still be entered).
- Bonuses targeted:
  - Best Codelab/Tutorial ($3,500): `docs/CODELAB.md` exists.
  - Best Use of QNX-specific tech ($3,500): targeted, on the strength of the
    QNX primitives in `native/platform/qnx8/qnx_rt_daemon.cpp` —
    `ChannelCreate(_NTO_CHF_FIXED_PRIORITY)`, `TimerCreate` +
    `SIGEV_PULSE_INIT` (1 kHz / 200 Hz / 50 Hz pulses on a
    `ConnectAttach(_NTO_SIDE_CHANNEL)` connection), separate
    `MsgReceivePulse` control channel and `name_attach("servort")`
    `MsgReceive`/`MsgReply` RPC channel, `SCHED_FIFO` priority split (50 vs 10),
    `slog2f` fault audit. These are in code but **UNVERIFIED**: the daemon has
    never been compiled with `qcc` (no SDP on the build machine); it was only
    syntax-checked against stub headers (Gate #2, and again 2026-12-15 after
    the slog2 and `-lang-c++` fixes: MSVC `/W4 /D__QNXNTO__` against stubs,
    exit 0). If a real SDP build log is committed to `docs/evidence/`, replace
    this paragraph with "builds with QNX SDP 8.0 qcc for aarch64le and x86_64
    (log: docs/evidence/qcc-build.log)".

## Devpost form mapping (judging criteria)

- Technological Implementation: pure ISO C++17 cascaded dual-loop controller +
  latched safety watchdog (`native/core/`) proven on the host by CTest and by
  the Python verifier (`src/qnx_servort/`). Verified locally 2026-12-09:
  `uv run ruff check .` exit 0, `uv run ruff format --check .` exit 0,
  `uv run pyright` 0 errors, `uv run pytest -q` 54 passed, `uv build` exit 0,
  native CTest (`servort_core_tests`) 1/1 passed on the existing MSVC build.
  The QNX 8.0 daemon cross-compile/QEMU/Pi 5 run is a human step
  (`HUMAN_WORK_LIST.md` sections 1–3) — do not claim it as done.
- Design: one deterministic core, three front-ends (host simulator, Python
  verifier, QNX daemon); scenario-identity dispatch in the verifier means a
  watchdog that never brakes, or a healthy run that spuriously brakes, FAILs
  (Gate #2 mutation-tested).
- Potential Impact: servo joints in robotics/industrial/automotive systems QNX
  serves; a <= 1-tick latched fail-safe brake with an auditable fault trail.
- Innovation & AI Creativity: priority-isolated pulse loops (RPC traffic can
  never steal watchdog pulses), zero heap allocations in the control step.

## Verified numbers allowed in the submission text

- `uv run qnx-servort verify --scenario all` exit 0, 5/5 scenarios PASS:
  step_response rise 0.3328 s, settling 0.5500 s, overshoot 0.95%,
  ss_err 0.00646 rad; load_disturbance settling 0.6780 s; deadline_overrun /
  watchdog_starvation / nan_sensor all brake at 0.000 ticks (run 2026-12-09).
- Tight envelope: `uv run qnx-servort verify --scenario step_response --max-overshoot-pct 0.1`
  exits 1 with `overshoot 0.95% exceeds limit 0.10%` (run 2026-12-09).
- Tests: 54 passed on 2026-12-09 (re-run before submitting).
- No other metrics. In particular: do not claim any QNX target timing.

## Human steps (exact)

1. Create the public repo and push this directory (licence file `LICENSE` is
   present, MIT — confirm it is the licence you intend before pushing).
2. Register on https://qnx.devpost.com/ and start the submission; tick the
   Codelab bonus and the Best Use of QNX-specific tech bonus, linking
   `docs/CODELAB.md` and `native/platform/qnx8/qnx_rt_daemon.cpp`.
3. Install QNX SDP 8.0 (free non-commercial licence via a myQNX account),
   then follow `HUMAN_WORK_LIST.md` section 1 exactly:
   `source ~/qnx800/qnxsdp-env.sh` and `bash native/scripts/build_qnx8.sh`
   (bash on the SDP host).
   The two known first-compile checkpoints were applied in code on
   2026-12-15 (`-lang-c++` in `Makefile.qnx`, `q++` in the toolchain file,
   `slog2_register` + `slog2_set_default_buffer` in the daemon), still
   unverified against real SDP headers. Then section 2 (QEMU `--selftest`
   PASS) or section 3 (Pi 5). Until a beat actually runs, describe it as
   pending.
4. Record the video (under 2:50) following `docs/DEMO_SCRIPT.md`; upload it
   to YouTube as **Public** (the rules say "publicly visible on YouTube";
   do not use Unlisted) and paste the URL.
5. Paste into the form: repo URL, video URL, README introduction (including
   its UNVERIFIED QNX status block), and the README Quickstart commands.
6. Submit before Tue 2026-12-15 14:00 ET. Community voting runs Jan 15–29
   2027; one vote per person, no vote manipulation.
