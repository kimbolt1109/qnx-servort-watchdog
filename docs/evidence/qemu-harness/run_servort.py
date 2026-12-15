"""ServoRT on QNX: daemon + RPC client + a provoked fault. Deterministic virtual time (-icount)."""
import pathlib, sys, time
from vm import QnxVm

HERE = pathlib.Path(__file__).resolve().parent
icount = sys.argv[1] if len(sys.argv) > 1 else "shift=1,sleep=off"
name = sys.argv[2] if len(sys.argv) > 2 else "servort_run"
vm = QnxVm(accel="tcg", smp="1", kernel=HERE / "ifs_new.bin", icount=icount if icount != "none" else None, log=f"{name}.serial.log")
log = []

def step(cmd, timeout=60):
    out, rc = vm.run(cmd, timeout)
    log.append((cmd, out, rc))
    print(f"$ {cmd}\n{out}\n[rc={rc}]")
    return out, rc

t0 = time.time()
try:
    vm.start()
    vm.wait(r"Process count:\d+", 600, from_start=True)
    time.sleep(6)
    vm.pos = len(vm.text())
    vm.wait_shell(180)
    vm.run("stty -echo 2>/dev/null; PS1='QNX# '; export PS1; cd /tmp")
    print(f"shell after {time.time() - t0:.0f}s (icount={icount})")
    step("uname -a")
    step("cp /proc/boot/qnx_rt_daemon /proc/boot/servort_ctl /tmp/ && chmod +x /tmp/qnx_rt_daemon /tmp/servort_ctl && echo copied")
    step("/tmp/qnx_rt_daemon --selftest")
    step("/tmp/qnx_rt_daemon & echo started $!", 20)
    for i in range(4):
        step("sleep 1; /tmp/servort_ctl status", 30)
    step("/tmp/servort_ctl target 0.5", 30)
    step("sleep 2; /tmp/servort_ctl status", 30)
    step("pidin -p qnx_rt_daemon 2>&1 | head -6", 20)
    print("--- provoke a fault: starve the control thread with a priority-60 FIFO busy loop")
    step("on -p 60f ksh -c 'i=0; while [ $i -lt 4000 ]; do i=$((i+1)); done'; echo hog done", 120)
    step("/tmp/servort_ctl status", 30)
    step("/tmp/servort_ctl target 1.0; sleep 1; /tmp/servort_ctl status", 30)
    step("slog2info 2>&1 | grep -i servort | tail -6; true", 30)
    step("/tmp/servort_ctl shutdown; sleep 1; pidin -p qnx_rt_daemon 2>&1 | head -3; true", 30)
finally:
    (HERE / f"{name}.txt").write_text("\n".join(f"$ {c}\n{o}\n[rc={r}]" for c, o, r in log), encoding="utf-8")
    vm.stop()
print("done in", int(time.time() - t0), "s")
