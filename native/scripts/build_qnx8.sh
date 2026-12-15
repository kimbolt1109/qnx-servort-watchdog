#!/usr/bin/env bash
# Reproducible QNX 8.0 cross-build of the servort daemon for both targets:
#   aarch64le -> Raspberry Pi 5, x86_64 -> QNX Everywhere QEMU.
# Prerequisite: QNX SDP 8.0 installed and its environment sourced, e.g.
#   source ~/qnx800/qnxsdp-env.sh
set -euo pipefail

: "${QNX_HOST:?source qnxsdp-env.sh from the QNX SDP 8.0 installation first}"
: "${QNX_TARGET:?source qnxsdp-env.sh from the QNX SDP 8.0 installation first}"

cd "$(dirname "$0")/.."

for ARCH in aarch64le x86_64; do
    cmake -S . -B "build/qnx8-${ARCH}" \
        -DCMAKE_TOOLCHAIN_FILE=cmake/qnx8-toolchain.cmake \
        -DQNX_ARCH="${ARCH}" \
        -DCMAKE_BUILD_TYPE=Release
    cmake --build "build/qnx8-${ARCH}"
done

echo "Built:"
echo "  build/qnx8-aarch64le/qnx_rt_daemon  (Raspberry Pi 5)"
echo "  build/qnx8-x86_64/qnx_rt_daemon     (QNX Everywhere QEMU)"
echo "Alternative without CMake: make -f Makefile.qnx all"
