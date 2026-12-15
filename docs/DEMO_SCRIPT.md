# Demo script — QNX-ServoRT (under 3 minutes)

Record the terminal only. Every host number below is from a run executed
2026-12-09 on this Windows/MSVC machine. Any beat marked
**[human: SDP target]** must be recorded on a machine with QNX SDP 8.0 —
do not narrate it as done until it has actually run there.

Commands are shown for Windows PowerShell 5.1 (the recording machine).
Bash equivalents: `echo "exit=$LASTEXITCODE"` → `echo "exit=$?"`;
`| Out-File -Encoding ascii trace.json` → `> trace.json`;
`& $ctest ...` → `ctest ...` (CMake bin on PATH);
`$env:APP_LOG_LEVEL = 'error'` → `export APP_LOG_LEVEL=error`.

Run every beat from the `qnx-servort-watchdog` repo root. Before recording
(PowerShell) — bare `ctest` is not on PATH on this machine (verified
2026-12-09: `CommandNotFoundException`), so use the VS2022 path:

```powershell
$env:APP_LOG_LEVEL = 'error'
$ctest = 'C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\ctest.exe'
```

## 0:00–0:25 — five scenarios pass immediately

```powershell
uv run qnx-servort verify --scenario all
```

Narration: "Step response settles in 0.55 s at 0.95% overshoot; a load
disturbance is rejected; and the three fault scenarios — deadline overrun,
watchdog starvation, NaN encoder — all brake in 0.000 ticks: torque is
gated to zero within one control tick. 5/5, exit 0."

## 0:25–0:50 — the gate has teeth

```powershell
uv run qnx-servort verify --scenario step_response --max-overshoot-pct 0.1; echo "exit=$LASTEXITCODE"
```

"This is the same healthy trace against a 0.1% overshoot envelope: FAIL,
exit 1. The verifier dispatches on scenario identity, so a watchdog that
never brakes — or a healthy run that spuriously brakes — cannot pass."

## 0:50–1:20 — gates and native core

```powershell
uv run pytest -q
& $ctest --test-dir native/build -C Release --output-on-failure
```

"54 Python tests green; the MSVC C++17 core passes its CTest suite,
including zero heap allocations in the 1 kHz control step."

## 1:20–1:50 — offline trace audit

```powershell
& .\native\build\Release\host_sim_cli.exe --scenario load_disturbance --format json | Out-File -FilePath trace.json -Encoding ascii
uv run qnx-servort analyze-trace trace.json
```

"Record a trace from the native simulator, audit it later with the same
envelope. No hardware needed for any of this." (PowerShell's `>`
redirection writes UTF-16LE, which `analyze-trace` rejects as not valid
UTF-8 — verified 2026-12-09; `-Encoding ascii` keeps the JSON readable.
In bash, plain `>` is fine.)

## 1:50–2:40 — the QNX daemon **[human: SDP target]**

On the SDP/QNX target (bash):

```bash
source ~/qnx800/qnxsdp-env.sh
bash native/scripts/build_qnx8.sh
# on QEMU or Pi 5:
/tmp/qnx_rt_daemon --selftest
```

Narration (only if recorded): "The same core as a QNX 8.0 daemon:
fixed-priority pulse channel, 1 kHz / 200 Hz / 50 Hz timer pulses,
priority-separated setpoint RPC, `slog2f` fault audit (`slog2info`)."

If the Pi 5 beat has not run, end with: "The QNX daemon in
`native/platform/qnx8/qnx_rt_daemon.cpp` **builds with the QNX SDP 8.0.6 compiler**
for aarch64le and x86_64 and **runs on QNX 8.0 under QEMU**
(`docs/evidence/QNX_BUILD.md`, `docs/evidence/QNX_RUN.md`). It has **not been run on
real hardware** — the Raspberry Pi 5 steps are in `HUMAN_WORK_LIST.md`."

## 2:40–3:00 — close

Point at `docs/CODELAB.md` and ADR 002: "Deterministic cascaded servo
control with a priority-isolated, latched fail-safe watchdog — verified on
the host, and cross-compiled with the QNX SDP 8.0.6 toolchain."
