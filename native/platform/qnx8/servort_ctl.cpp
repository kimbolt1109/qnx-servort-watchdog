// servort_ctl: command-line client for the qnx_rt_daemon setpoint/status RPC.
//
//   servort_ctl status            print theta, torque and the safety state
//   servort_ctl target <rad>      set the position setpoint
//   servort_ctl shutdown          stop the daemon
//
// It reaches the daemon by name: name_open("servort") finds the channel that the daemon
// registered with name_attach("servort"), then one MsgSend carries the request and the reply.
// The two structs below must match RpcRequest / RpcReply in qnx_rt_daemon.cpp.
#ifdef __QNXNTO__

#include <sys/dispatch.h>
#include <sys/iomsg.h>

#include <cerrno>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace {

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

const char* state_name(int state) {
    switch (state) {
        case 0: return "INIT";
        case 1: return "ARMED";
        case 2: return "ACTIVE";
        case 3: return "FAULT_SAFE_BRAKE";
        default: return "UNKNOWN";
    }
}

int usage() {
    std::fprintf(stderr, "usage: servort_ctl status | target <rad> | shutdown\n");
    return 2;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        return usage();
    }
    RpcRequest request;
    std::memset(&request, 0, sizeof(request));
    if (std::strcmp(argv[1], "status") == 0) {
        request.type = kRpcStatus;
    } else if (std::strcmp(argv[1], "shutdown") == 0) {
        request.type = kRpcShutdown;
    } else if (std::strcmp(argv[1], "target") == 0 && argc == 3) {
        request.type = kRpcSetTarget;
        request.target_rad = std::strtod(argv[2], nullptr);
    } else {
        return usage();
    }

    const int coid = name_open("servort", 0);
    if (coid == -1) {
        std::fprintf(stderr, "servort_ctl: name_open(\"servort\") failed (errno %d): is qnx_rt_daemon running?\n",
                     errno);
        return 1;
    }
    RpcReply reply;
    std::memset(&reply, 0, sizeof(reply));
    if (MsgSend(coid, &request, sizeof(request), &reply, sizeof(reply)) == -1) {
        std::fprintf(stderr, "servort_ctl: MsgSend failed (errno %d)\n", errno);
        name_close(coid);
        return 1;
    }
    name_close(coid);
    std::printf("status=%d theta_rad=%.6f torque_nm=%.6f state=%s\n", reply.status, reply.theta_rad,
                reply.torque_nm, state_name(reply.state));
    return reply.status == 0 ? 0 : 1;
}

#else  // !__QNXNTO__

#include <cstdio>

int main() {
    std::fprintf(stderr, "servort_ctl requires QNX Neutrino (__QNXNTO__); build it with qcc.\n");
    return 1;
}

#endif  // __QNXNTO__
