# ServoRT on QNX SDP 8.0: build evidence

This page records what was built against the real QNX 8.0 toolchain, how to repeat it, and
what it does not prove. Everything below was produced on 2026-12-15 (KST).

## Toolchain

| Item | Value |
| --- | --- |
| Host | Windows 11 Pro |
| SDK | QNX Software Development Platform 8.0.6 (GA8.0.6, baseline 8.0 build 141), installed with QNX Software Center 2.0.4 under a myQNX non-commercial licence |
| Compiler | `qcc`/`q++` driving GCC 12.2.0 (`gcc_ntox86_64_cxx`, `gcc_ntoaarch64le_cxx`) |
| Flags | `-std=gnu++17 -O2 -Wall -Wextra -Wpedantic -lslog2` |

## Result

`native/platform/qnx8/qnx_rt_daemon.cpp` plus the three core sources compile and link for both
supported targets with zero compiler warnings.

| Target | Binary | Size | ELF header (`readelf -h`) |
| --- | --- | --- | --- |
| x86_64 (QNX QEMU image) | `native/build/qnx8-x86_64/qnx_rt_daemon` | 20,688 bytes | ELF64, little endian, Machine: x86-64 |
| aarch64le (Raspberry Pi 5) | `native/build/qnx8-aarch64le/qnx_rt_daemon` | 21,320 bytes | ELF64, little endian, Machine: AArch64 |

SHA-256 values are in `SHA256SUMS.txt`; the full compiler output and `readelf` headers are in
`build-x86_64.log` and `build-aarch64le.log`. Deleting the binaries and rebuilding gave
byte-identical files (same SHA-256).

Two other documented routes also build against the same SDK: `make -f Makefile.qnx all`
(both targets, exit 0, same binary sizes) and the CMake toolchain
(`native/cmake/qnx8-toolchain.cmake`, `-DQNX_ARCH=x86_64`; the aarch64le CMake configuration was
not run separately).

`servort_ctl`, a small client for the daemon's RPC channel, builds with the same flags and no warnings.

## Repeat it

```bat
rem 1. Install the SDP with QNX Software Center (folder %USERPROFILE%\qnx800).
rem 2. From the repository root:
docs\evidence\build_qnx8.cmd
```

On a Windows host keep the checkout in a path without spaces if you build through CMake: the
QNX driver mangles absolute source paths that contain a space (the script above uses relative
paths and is not affected).

## What the first real build found

Nothing in this project had been compiled against real QNX headers before this run. It turned
up three build-system defects, all fixed in the same commit:

1. `native/CMakeLists.txt` forced `CMAKE_CXX_EXTENSIONS OFF` and `native/Makefile.qnx` passed
   `-std=c++17`, so QNX builds used strict C++17, which hides `SIGEV_PULSE_INIT`,
   `clock_gettime` and `CLOCK_MONOTONIC` (they sit behind `__EXT_QNX`). QNX builds now use
   `-std=gnu++17`; host builds stay strict.
2. `native/cmake/qnx8-toolchain.cmake` named `qcc`/`q++` without `.exe`, which fails on a Windows
   host.
3. The same toolchain file never set an archiver, so the static `servort_core` library could not
   be linked. It now sets the QNX `ntox86_64-ar` / `ntoaarch64-ar` and `ranlib`.

The daemon source itself needed no change.

## What this does and does not prove

- Proven: the daemon source is valid for the QNX 8.0.6 headers and libraries and links for both
  architectures.
- Not proven by this page: behaviour on a QNX target. That is recorded in `QNX_RUN.md` next to this
  file (x86_64 under QEMU). The aarch64le build has not been run.
- The control-loop numbers in the README (jitter, deadline) come from the host simulator, not
  from QNX hardware.
