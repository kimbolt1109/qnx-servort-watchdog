// Portable ISO C++17 host simulator: runs the deterministic servort core and
// emits JSON/CSV telemetry traces for the Python verification CLI.
//
// Usage: host_sim_cli --scenario <name> --format json|csv
// Scenarios: step_response, load_disturbance, deadline_overrun,
//            watchdog_starvation, nan_sensor
#include "pid_controller.hpp"
#include "plant_model.hpp"
#include "safety_watchdog.hpp"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace {

constexpr double kInnerDtS = 0.001;  // 1 kHz inner velocity loop
constexpr int kOuterEvery = 5;       // 200 Hz outer position loop
constexpr int kPulseEvery = 20;      // 50 Hz watchdog pulse
constexpr double kTargetRad = 1.0;

struct Sample {
    double t_s;
    double theta_rad;
    double omega_rad_s;
    double torque_nm;
    const char* state;
    bool deadline_miss;
    bool watchdog_miss;
};

struct ScenarioSpec {
    const char* name;
    int ticks;
    double load_torque_nm;
    int load_tick;          // -1: no load disturbance
    int overrun_tick;       // -1: no deadline overrun injected
    int nan_tick;           // -1: no NaN encoder fault injected
    int starve_after_tick;  // -1: watchdog pulses forever
};

constexpr ScenarioSpec kScenarios[] = {
    {"step_response", 1000, 0.0, -1, -1, -1, -1},
    {"load_disturbance", 1600, 1.0, 500, -1, -1, -1},
    {"deadline_overrun", 600, 0.0, -1, 300, -1, -1},
    {"watchdog_starvation", 600, 0.0, -1, -1, -1, 300},
    {"nan_sensor", 600, 0.0, -1, -1, 300, -1},
};

struct Trace {
    const ScenarioSpec* spec;
    std::vector<Sample> samples;
    bool has_fault;
    double fault_t_s;
};

Trace run_scenario(const ScenarioSpec& spec) {
    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    Trace trace{&spec, {}, false, 0.0};
    trace.samples.reserve(static_cast<std::size_t>(spec.ticks));

    for (int tick = 0; tick < spec.ticks; ++tick) {
        const double t = static_cast<double>(tick) * kInnerDtS;
        if (spec.load_tick >= 0 && tick == spec.load_tick) {
            plant.set_load_torque_nm(spec.load_torque_nm);
        }
        const bool pulse_due = (tick % kPulseEvery) == 0;
        const bool pulse =
            pulse_due && !(spec.starve_after_tick >= 0 && tick > spec.starve_after_tick);
        const bool overrun = (tick == spec.overrun_tick);
        double theta = plant.theta_rad();
        const double omega = plant.omega_rad_s();
        if (spec.nan_tick >= 0 && tick >= spec.nan_tick) {
            theta = std::nan("");
        }
        const bool outer_tick = (tick % kOuterEvery) == 0;
        const double commanded = pid.step(kTargetRad, theta, omega, outer_tick);
        const servort::SafetyState state =
            watchdog.update(overrun, pulse, theta, omega, false);
        const double applied = watchdog.gate_torque(commanded);
        plant.step(applied, kInnerDtS);
        const bool watchdog_miss =
            watchdog.ticks_since_watchdog_pulse() >
            servort::kDefaultWatchdogConfig.watchdog_timeout_ticks;
        trace.samples.push_back(
            Sample{t, theta, omega, applied, watchdog.state_name(), overrun, watchdog_miss});
        if (state == servort::SafetyState::FAULT_SAFE_BRAKE && !trace.has_fault) {
            trace.has_fault = true;
            // Fault detection instant: injection tick for overrun/NaN faults;
            // watchdog timeout expiry for pulse starvation (last pulse tick +
            // timeout + 1). The brake must engage within <= 1 tick of this.
            if (spec.starve_after_tick >= 0) {
                const int detection_tick =
                    spec.starve_after_tick +
                    servort::kDefaultWatchdogConfig.watchdog_timeout_ticks + 1;
                trace.fault_t_s = static_cast<double>(detection_tick) * kInnerDtS;
            } else {
                trace.fault_t_s = t;
            }
        }
    }
    return trace;
}

void print_json_number(double value) {
    if (std::isfinite(value)) {
        std::printf("%.6f", value);
    } else {
        std::printf("null");  // invalid encoder reading (NaN) is JSON null
    }
}

void emit_json(const Trace& trace) {
    std::printf("{\"scenario\":\"%s\",\"control_period_s\":%.6f,", trace.spec->name,
                kInnerDtS);
    if (trace.has_fault) {
        std::printf("\"fault_t_s\":%.6f,", trace.fault_t_s);
    } else {
        std::printf("\"fault_t_s\":null,");
    }
    std::printf("\"samples\":[");
    for (std::size_t i = 0; i < trace.samples.size(); ++i) {
        const Sample& s = trace.samples[i];
        if (i > 0) {
            std::printf(",");
        }
        std::printf("{\"t_s\":%.6f,\"theta_rad\":", s.t_s);
        print_json_number(s.theta_rad);
        std::printf(",\"omega_rad_s\":");
        print_json_number(s.omega_rad_s);
        std::printf(",\"torque_nm\":");
        print_json_number(s.torque_nm);
        std::printf(",\"state\":\"%s\",\"deadline_miss\":%s,\"watchdog_miss\":%s}", s.state,
                    s.deadline_miss ? "true" : "false",
                    s.watchdog_miss ? "true" : "false");
    }
    std::printf("]}\n");
}

void emit_csv_number(double value) {
    if (std::isfinite(value)) {
        std::printf("%.6f", value);
    } else {
        std::printf("nan");
    }
}

void emit_csv(const Trace& trace) {
    std::printf("# scenario=%s,control_period_s=%.6f,fault_t_s=", trace.spec->name,
                kInnerDtS);
    if (trace.has_fault) {
        std::printf("%.6f\n", trace.fault_t_s);
    } else {
        std::printf("null\n");
    }
    std::printf("t_s,theta_rad,omega_rad_s,torque_nm,state,deadline_miss,watchdog_miss\n");
    for (const Sample& s : trace.samples) {
        std::printf("%.6f,", s.t_s);
        emit_csv_number(s.theta_rad);
        std::printf(",");
        emit_csv_number(s.omega_rad_s);
        std::printf(",");
        emit_csv_number(s.torque_nm);
        std::printf(",%s,%d,%d\n", s.state, s.deadline_miss ? 1 : 0,
                    s.watchdog_miss ? 1 : 0);
    }
}

void print_usage() {
    std::printf(
        "usage: host_sim_cli [--scenario <name>] [--format json|csv]\n"
        "scenarios: step_response, load_disturbance, deadline_overrun,\n"
        "           watchdog_starvation, nan_sensor\n");
}

}  // namespace

int main(int argc, char** argv) {
    std::string scenario = "step_response";
    std::string format = "json";
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--scenario" && i + 1 < argc) {
            scenario = argv[++i];
        } else if (arg == "--format" && i + 1 < argc) {
            format = argv[++i];
        } else if (arg == "--help" || arg == "-h") {
            print_usage();
            return 0;
        } else {
            std::fprintf(stderr, "unknown or incomplete argument: %s\n", arg.c_str());
            print_usage();
            return 2;
        }
    }

    const ScenarioSpec* spec = nullptr;
    for (const ScenarioSpec& candidate : kScenarios) {
        if (scenario == candidate.name) {
            spec = &candidate;
            break;
        }
    }
    if (spec == nullptr) {
        std::fprintf(stderr, "unknown scenario: %s\n", scenario.c_str());
        print_usage();
        return 2;
    }
    if (format != "json" && format != "csv") {
        std::fprintf(stderr, "unknown format: %s (expected json or csv)\n", format.c_str());
        return 2;
    }

    const Trace trace = run_scenario(*spec);
    if (format == "json") {
        emit_json(trace);
    } else {
        emit_csv(trace);
    }
    return 0;
}
