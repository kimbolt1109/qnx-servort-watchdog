#!/usr/bin/env bash
# Exact reproducible QNX Everywhere QEMU boot, deploy and smoke-test steps for
# the x86_64 servort daemon. Requires the QNX 8.0 QEMU image from QNX Everywhere
# (https://www.qnx.com/getqnx) and qemu-system-x86_64 on the host.
#
#   QEMU_IMAGE_DIR=~/qnx800-qemu ./scripts/run_qemu.sh
#
# NOTE: unverified locally (no QNX SDP 8.0 / QEMU image on this machine);
# tracked in HUMAN_WORK_LIST.md.
set -euo pipefail

cd "$(dirname "$0")/.."
QEMU_IMAGE_DIR="${QEMU_IMAGE_DIR:-$HOME/qnx800-qemu}"
QEMU_IMAGE="${QEMU_IMAGE_DIR}/qnx8-qemu.img"
SSH_PORT="${SSH_PORT:-2222}"
DAEMON=build/qnx8-x86_64/qnx_rt_daemon

[ -f "${QEMU_IMAGE}" ] || { echo "missing QEMU image: ${QEMU_IMAGE}" >&2; exit 1; }
[ -x "${DAEMON}" ] || { echo "build first: ./scripts/build_qnx8.sh" >&2; exit 1; }

# 1. Boot the QNX Everywhere QEMU image (headless, ssh forwarded to :2222).
#    If the image ships its own runqemu.sh, prefer it; the manual command below
#    is the equivalent reproducible invocation.
qemu-system-x86_64 \
    -m 2048 -smp 2 \
    -drive "file=${QEMU_IMAGE},format=raw,if=virtio" \
    -netdev "user,id=n0,hostfwd=tcp::${SSH_PORT}-:22" \
    -device virtio-net-pci,netdev=n0 \
    -serial mon:stdio -display none &
QEMU_PID=$!
trap 'kill ${QEMU_PID} 2>/dev/null || true' EXIT

# 2. Wait for the QNX sshd to accept connections.
for _ in $(seq 1 60); do
    if ssh -p "${SSH_PORT}" -o StrictHostKeyChecking=no \
           -o ConnectTimeout=2 root@localhost true 2>/dev/null; then
        break
    fi
    sleep 2
done

# 3. Deploy the daemon.
scp -P "${SSH_PORT}" -o StrictHostKeyChecking=no \
    "${DAEMON}" root@localhost:/tmp/qnx_rt_daemon

# 4. Smoke-test: deterministic 1 s step-response selftest on the QNX target.
ssh -p "${SSH_PORT}" -o StrictHostKeyChecking=no \
    root@localhost "chmod +x /tmp/qnx_rt_daemon && /tmp/qnx_rt_daemon --selftest"

echo "QEMU smoke test complete."
