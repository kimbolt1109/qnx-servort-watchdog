// QNX 8.0 Neutrino real-time servo daemon.
//
// Authentic QNX RT structure, guarded by __QNXNTO__:
//   * ChannelCreate(_NTO_CHF_FIXED_PRIORITY) control channel, reached by the
//     timers through ConnectAttach (SIGEV_PULSE_INIT needs a connection id)
//   * TimerCreate(CLOCK_MONOTONIC, &sigev) with SIGEV_PULSE_INIT:
//       1 kHz inner velocity pulse, 200 Hz outer position pulse,
//       50 Hz watchdog pulse
//   * MsgReceivePulse control loop; MsgReceive + MsgReply setpoint RPC on a
//     separate name_attach("servort") channel so RPC traffic can never steal
//     a timer pulse
//   * SCHED_FIFO priority separation: control thread above RPC thread
//   * slog2f fault audit logging on every FAULT_SAFE_BRAKE transition
//
// The encoder/motor interface is the deterministic PlantModel stand-in until a
// real driver is wired (see HUMAN_WORK_LIST.md). Build with qcc via
// cmake/qnx8-toolchain.cmake or Makefile.qnx; link only -lslog2 (pthread/rt/dl
// live in QNX libc). --selftest runs a 1 s deterministic smoke test.
#ifdef __QNXNTO__

#include "pid_controller.hpp"
#include "plant_model.hpp"
#include "safety_watchdog.hpp"

#include <pthread.h>
#include <sched.h>
#include <sys/dispatch.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>
#include <sys/siginfo.h>
#include <sys/slog2.h>
#include <unistd.h>

#include <atomic>
#include <cerrno>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>

namespace {

constexpr int kPulseInner = 1;
constexpr int kPulseOuter = 2;
constexpr int kPulseWatchdog = 3;
constexpr int kControlPriority = 50;  // SCHED_FIFO: pulse-driven control
constexpr int kRpcPriority = 10;      // SCHED_FIFO: setpoint RPC / telemetry
constexpr double kInnerDtS = 0.001;
constexpr double kTargetRad = 1.0;

// Application message types sit above _IO_MAX so they never collide with the
// _IO_CONNECT / io-msg traffic that name_open() sends to a name_attach channel.
constexpr std::uint16_t kRpcSetTarget = _IO_MAX + 1;
constexpr std::uint16_t kRpcStatus = _IO_MAX + 2;
constexpr std::uint16_t kRpcShutdown = _IO_MAX + 3;

struct RpcRequest {
    std::uint16_t type;
    double target_rad;
};

struct RpcReply {
    int status;
    double theta_rad;
    double torque_nm;
    int state;
};

std::atomic<double> g_target_rad{kTargetRad};
std::atomic<bool> g_running{true};
std::atomic<bool> g_estop{false};
std::atomic<double> g_theta_rad{0.0};
std::atomic<double> g_torque_nm{0.0};
std::atomic<int> g_state{static_cast<int>(servort::SafetyState::INIT)};

// slog2f(NULL, ...) writes to the default buffer set by slog2_set_default_buffer(),
// so register one buffer set at startup (QNX 8.0 slog2_register example layout).
void init_slog2() {
    slog2_buffer_set_config_t config;
    std::memset(&config, 0, sizeof(config));
    slog2_buffer_t buffer = NULL;
    config.buffer_set_name = "servort";
    config.num_buffers = 1;
    config.verbosity_level = SLOG2_INFO;
    config.buffer_config[0].buffer_name = "servort_audit";
    config.buffer_config[0].num_pages = 4;
    if (slog2_register(&config, &buffer, 0) == -1) {
        std::fprintf(stderr, "servort: slog2_register failed (errno %d); audit log disabled\n",
                     errno);
        return;
    }
    slog2_set_default_buffer(buffer);
}

void set_fifo_priority(int priority) {
    struct sched_param param;
    std::memset(&param, 0, sizeof(param));
    param.sched_priority = priority;
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &param) != 0) {
        slog2f(NULL, 0, SLOG2_ERROR, "servort: SCHED_FIFO priority %d denied", priority);
    }
}

void* control_thread(void* arg) {
    const int chid = *static_cast<int*>(arg);  // pulse-only control channel
    set_fifo_priority(kControlPriority);

    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    bool outer_due = false;
    bool watchdog_pulse = false;
    struct timespec last_inner;
    clock_gettime(CLOCK_MONOTONIC, &last_inner);

    _pulse pulse;
    while (g_running.load(std::memory_order_relaxed)) {
        if (MsgReceivePulse(chid, &pulse, sizeof(pulse), NULL) != 0) {
            continue;
        }
        switch (pulse.code) {
            case kPulseOuter:
                outer_due = true;
                break;
            case kPulseWatchdog:
                watchdog_pulse = true;
                break;
            case kPulseInner: {
                struct timespec now;
                clock_gettime(CLOCK_MONOTONIC, &now);
                const double elapsed =
                    static_cast<double>(now.tv_sec - last_inner.tv_sec) +
                    1e-9 * static_cast<double>(now.tv_nsec - last_inner.tv_nsec);
                last_inner = now;
                const bool overrun = elapsed > 1.5 * kInnerDtS;
                const double theta = plant.theta_rad();
                const double omega = plant.omega_rad_s();
                const double commanded =
                    pid.step(g_target_rad.load(), theta, omega, outer_due);
                outer_due = false;
                const servort::SafetyState previous = watchdog.state();
                const servort::SafetyState state = watchdog.update(
                    overrun, watchdog_pulse, theta, omega, g_estop.load());
                watchdog_pulse = false;
                const double applied = watchdog.gate_torque(commanded);
                plant.step(applied, kInnerDtS);
                g_theta_rad.store(plant.theta_rad());
                g_torque_nm.store(applied);
                g_state.store(static_cast<int>(state));
                if (state == servort::SafetyState::FAULT_SAFE_BRAKE &&
                    previous != servort::SafetyState::FAULT_SAFE_BRAKE) {
                    slog2f(NULL, 0, SLOG2_ERROR,
                           "servort: FAULT_SAFE_BRAKE fault_code=%d theta=%.6f torque=0.0",
                           static_cast<int>(watchdog.fault_code()), theta);
                }
                break;
            }
            default:
                break;
        }
    }
    return NULL;
}

void* rpc_thread(void* arg) {
    const int chid = *static_cast<int*>(arg);  // name_attach("servort") channel
    set_fifo_priority(kRpcPriority);
    while (g_running.load(std::memory_order_relaxed)) {
        RpcRequest request;
        std::memset(&request, 0, sizeof(request));
        const int rcvid = MsgReceive(chid, &request, sizeof(request), NULL);
        if (rcvid <= 0) {
            continue;  // error, or a pulse (e.g. client disconnect): nothing to reply to
        }
        if (request.type == _IO_CONNECT) {
            MsgReply(rcvid, EOK, NULL, 0);  // name_open() handshake
            continue;
        }
        if (request.type > _IO_BASE && request.type <= _IO_MAX) {
            MsgError(rcvid, ENOSYS);
            continue;
        }
        RpcReply reply;
        reply.status = 0;
        reply.theta_rad = g_theta_rad.load();
        reply.torque_nm = g_torque_nm.load();
        reply.state = g_state.load();
        switch (request.type) {
            case kRpcSetTarget:
                if (std::isfinite(request.target_rad)) {
                    g_target_rad.store(request.target_rad);
                } else {
                    reply.status = -1;
                }
                break;
            case kRpcStatus:
                break;
            case kRpcShutdown:
                g_running.store(false);
                break;
            default:
                reply.status = -1;
                break;
        }
        MsgReply(rcvid, EOK, &reply, sizeof(reply));
    }
    return NULL;
}

// coid must be a connection id (ConnectAttach), not a channel id.
int create_pulse_timer(int coid, int code, std::uint64_t period_nsec) {
    struct sigevent event;
    SIGEV_PULSE_INIT(&event, coid, kControlPriority, code, 0);
    const int timer = TimerCreate(CLOCK_MONOTONIC, &event);
    if (timer == -1) {
        std::perror("TimerCreate");
        return timer;
    }
    struct _itimer period;
    period.nsec = period_nsec;
    period.interval_nsec = period_nsec;
    if (TimerSettime(timer, 0, &period, NULL) == -1) {
        std::perror("TimerSettime");
    }
    return timer;
}

int run_daemon() {
    int control_chid = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
    if (control_chid < 0) {
        std::perror("ChannelCreate");
        return 1;
    }
    const int control_coid = ConnectAttach(0, 0, control_chid, _NTO_SIDE_CHANNEL, 0);
    if (control_coid < 0) {
        std::perror("ConnectAttach");
        ChannelDestroy(control_chid);
        return 1;
    }
    name_attach_t* attach = name_attach(NULL, "servort", 0);
    if (attach == NULL) {
        std::perror("name_attach");
        ConnectDetach(control_coid);
        ChannelDestroy(control_chid);
        return 1;
    }
    int rpc_chid = attach->chid;

    const int inner_timer = create_pulse_timer(control_coid, kPulseInner, 1000000);    // 1 kHz
    const int outer_timer = create_pulse_timer(control_coid, kPulseOuter, 5000000);    // 200 Hz
    const int watchdog_timer =
        create_pulse_timer(control_coid, kPulseWatchdog, 20000000);  // 50 Hz

    pthread_t control_tid;
    pthread_t rpc_tid;
    pthread_create(&control_tid, NULL, control_thread, &control_chid);
    pthread_create(&rpc_tid, NULL, rpc_thread, &rpc_chid);
    slog2f(NULL, 0, SLOG2_INFO, "servort: daemon armed, chid=%d target=%.3f rad", control_chid,
           kTargetRad);
    pthread_join(control_tid, NULL);
    pthread_join(rpc_tid, NULL);

    TimerDestroy(inner_timer);
    TimerDestroy(outer_timer);
    TimerDestroy(watchdog_timer);
    name_detach(attach, 0);
    ConnectDetach(control_coid);
    ChannelDestroy(control_chid);
    return 0;
}

int run_selftest() {
    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    for (int tick = 0; tick < 1000; ++tick) {
        const double theta = plant.theta_rad();
        const double omega = plant.omega_rad_s();
        const double commanded = pid.step(kTargetRad, theta, omega, (tick % 5) == 0);
        watchdog.update(false, (tick % 20) == 0, theta, omega, false);
        plant.step(watchdog.gate_torque(commanded), kInnerDtS);
        if (watchdog.is_braked()) {
            std::fprintf(stderr, "selftest: FAIL unexpected brake at tick %d\n", tick);
            return 1;
        }
    }
    const double error = std::fabs(plant.theta_rad() - kTargetRad);
    if (error > 0.02) {
        std::fprintf(stderr, "selftest: FAIL steady-state error %.6f rad\n", error);
        return 1;
    }
    std::printf("selftest: PASS theta=%.6f rad error=%.6f rad\n", plant.theta_rad(), error);
    slog2f(NULL, 0, SLOG2_INFO, "servort: selftest PASS error=%.6f rad", error);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    init_slog2();
    if (argc > 1 && std::strcmp(argv[1], "--selftest") == 0) {
        return run_selftest();
    }
    return run_daemon();
}

#else  // !__QNXNTO__

#include <cstdio>

int main() {
    std::fprintf(stderr,
                 "qnx_rt_daemon requires QNX Neutrino (__QNXNTO__); build with qcc "
                 "(see native/scripts/build_qnx8.sh) or run host_sim_cli on the host.\n");
    return 1;
}

#endif  // __QNXNTO__
