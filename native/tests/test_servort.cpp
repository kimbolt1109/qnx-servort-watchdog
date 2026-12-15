// CTest suite for servort_core:
// (a) step response settles within the 2% band with < 10% overshoot
// (b) injected deadline overrun -> FAULT_SAFE_BRAKE, torque 0.0, <= 1 tick
// (c) NaN encoder reading immediately triggers FAULT_SAFE_BRAKE
// (d) watchdog pulse starvation triggers FAULT_SAFE_BRAKE
// (e) zero dynamic allocations during step(), guarded by a custom global
//     operator new counter that aborts on any allocation inside the hot loop
#include "pid_controller.hpp"
#include "plant_model.hpp"
#include "safety_watchdog.hpp"

#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <new>

namespace {
std::size_t g_new_calls = 0;
bool g_guard_active = false;
}  // namespace

void* operator new(std::size_t size) {
    ++g_new_calls;
    if (g_guard_active) {
        std::fprintf(stderr, "FATAL: heap allocation inside the guarded hot loop\n");
        std::abort();
    }
    void* ptr = std::malloc(size == 0 ? 1 : size);
    if (ptr == nullptr) {
        throw std::bad_alloc();
    }
    return ptr;
}

void operator delete(void* ptr) noexcept { std::free(ptr); }
void operator delete(void* ptr, std::size_t) noexcept { std::free(ptr); }
void* operator new[](std::size_t size) { return operator new(size); }
void operator delete[](void* ptr) noexcept { operator delete(ptr); }
void operator delete[](void* ptr, std::size_t) noexcept { operator delete(ptr); }

#define CHECK(cond)                                                             \
    do {                                                                        \
        if (!(cond)) {                                                          \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            return 1;                                                           \
        }                                                                       \
    } while (0)

namespace {

constexpr double kDtS = 0.001;
constexpr double kTargetRad = 1.0;

// Run one healthy control tick through controller + watchdog + plant.
void healthy_tick(servort::PidController& pid, servort::SafetyWatchdog& watchdog,
                  servort::PlantModel& plant, int tick) {
    const double theta = plant.theta_rad();
    const double omega = plant.omega_rad_s();
    const double commanded = pid.step(kTargetRad, theta, omega, (tick % 5) == 0);
    const bool pulse = (tick % 20) == 0;
    watchdog.update(false, pulse, theta, omega, false);
    plant.step(watchdog.gate_torque(commanded), kDtS);
}

int test_step_response_settles_with_low_overshoot() {
    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    const double band = 0.02 * kTargetRad;
    double max_theta = 0.0;
    int last_out_tick = -1;
    double t10 = -1.0;
    double t90 = -1.0;
    const int ticks = 1200;
    for (int tick = 0; tick < ticks; ++tick) {
        healthy_tick(pid, watchdog, plant, tick);
        CHECK(!watchdog.is_braked());
        const double theta = plant.theta_rad();
        const double t = static_cast<double>(tick) * kDtS;
        if (theta > max_theta) {
            max_theta = theta;
        }
        if (std::fabs(theta - kTargetRad) > band) {
            last_out_tick = tick;
        }
        if (t10 < 0.0 && theta >= 0.1 * kTargetRad) {
            t10 = t;
        }
        if (t90 < 0.0 && theta >= 0.9 * kTargetRad) {
            t90 = t;
        }
    }
    const double overshoot_pct = (max_theta - kTargetRad) / kTargetRad * 100.0;
    CHECK(overshoot_pct < 10.0);
    CHECK(t10 >= 0.0 && t90 >= 0.0);
    CHECK((t90 - t10) <= 0.5);            // rise time budget
    CHECK(last_out_tick >= 0);            // started out of band
    CHECK(last_out_tick <= 1000);         // settled within 1.0 s (2% band)
    CHECK(std::fabs(plant.theta_rad() - kTargetRad) <= band);
    std::printf("step response: overshoot %.3f%%, rise %.4f s, last-out tick %d\n",
                overshoot_pct, t90 - t10, last_out_tick);
    return 0;
}

int test_deadline_overrun_brakes_within_one_tick() {
    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    for (int tick = 0; tick < 100; ++tick) {
        healthy_tick(pid, watchdog, plant, tick);
    }
    CHECK(watchdog.state() == servort::SafetyState::ACTIVE);
    const double commanded =
        pid.step(kTargetRad, plant.theta_rad(), plant.omega_rad_s(), true);
    // Injected deadline overrun: the very same tick must latch the brake.
    const servort::SafetyState state =
        watchdog.update(true, false, plant.theta_rad(), plant.omega_rad_s(), false);
    CHECK(state == servort::SafetyState::FAULT_SAFE_BRAKE);  // latency 0 <= 1 tick
    CHECK(watchdog.gate_torque(commanded) == 0.0);
    CHECK(watchdog.gate_torque(1.5) == 0.0);
    CHECK(watchdog.fault_code() == servort::FaultCode::DEADLINE_OVERRUN);
    // Latched: a later healthy tick cannot clear the fault.
    const servort::SafetyState after =
        watchdog.update(false, true, plant.theta_rad(), plant.omega_rad_s(), false);
    CHECK(after == servort::SafetyState::FAULT_SAFE_BRAKE);
    CHECK(watchdog.gate_torque(1.5) == 0.0);
    return 0;
}

int test_nan_encoder_brakes_immediately() {
    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    for (int tick = 0; tick < 100; ++tick) {
        healthy_tick(pid, watchdog, plant, tick);
    }
    const servort::SafetyState state =
        watchdog.update(false, true, std::nan(""), plant.omega_rad_s(), false);
    CHECK(state == servort::SafetyState::FAULT_SAFE_BRAKE);
    CHECK(watchdog.fault_code() == servort::FaultCode::SENSOR_NAN);
    CHECK(watchdog.gate_torque(1.5) == 0.0);
    // Infinity is equally invalid.
    watchdog.reset();
    const servort::SafetyState inf_state =
        watchdog.update(false, true, 0.0, INFINITY, false);
    CHECK(inf_state == servort::SafetyState::FAULT_SAFE_BRAKE);
    CHECK(watchdog.fault_code() == servort::FaultCode::SENSOR_NAN);
    return 0;
}

int test_watchdog_starvation_brakes() {
    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    const int last_pulse_tick = 200;
    int brake_tick = -1;
    for (int tick = 0; tick <= 400; ++tick) {
        const double theta = plant.theta_rad();
        const double omega = plant.omega_rad_s();
        const double commanded = pid.step(kTargetRad, theta, omega, (tick % 5) == 0);
        const bool pulse = (tick % 20) == 0 && tick <= last_pulse_tick;
        const servort::SafetyState state =
            watchdog.update(false, pulse, theta, omega, false);
        plant.step(watchdog.gate_torque(commanded), kDtS);
        if (state == servort::SafetyState::FAULT_SAFE_BRAKE && brake_tick < 0) {
            brake_tick = tick;
        }
    }
    const int expected =
        last_pulse_tick + servort::kDefaultWatchdogConfig.watchdog_timeout_ticks + 1;
    CHECK(brake_tick == expected);  // deterministic detection, brake same tick
    CHECK(watchdog.fault_code() == servort::FaultCode::WATCHDOG_TIMEOUT);
    CHECK(watchdog.gate_torque(1.5) == 0.0);
    std::printf("watchdog starvation: brake at tick %d (last pulse %d)\n", brake_tick,
                last_pulse_tick);
    return 0;
}

int test_zero_allocations_in_step() {
    // Warm up stdio so its buffers are allocated before the guard engages.
    std::printf("zero-allocation guard: warming up stdio\n");
    std::fflush(stdout);
    servort::PidController pid(servort::kDefaultCascadeConfig);
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    servort::PlantModel plant(servort::kDefaultPlantConfig);
    const std::size_t before = g_new_calls;
    g_guard_active = true;
    for (int tick = 0; tick < 2000; ++tick) {
        const double commanded =
            pid.step(kTargetRad, plant.theta_rad(), plant.omega_rad_s(), (tick % 5) == 0);
        const servort::SafetyState state = watchdog.update(
            false, (tick % 20) == 0, plant.theta_rad(), plant.omega_rad_s(), false);
        plant.step(watchdog.gate_torque(commanded), kDtS);
        (void)state;
    }
    g_guard_active = false;
    CHECK(g_new_calls == before);
    std::printf("zero-allocation guard: %zu allocations during 2000 hot-loop ticks\n",
                g_new_calls - before);
    return 0;
}

int test_estop_and_range_faults() {
    servort::SafetyWatchdog watchdog(servort::kDefaultWatchdogConfig);
    const servort::SafetyState estop = watchdog.update(false, true, 0.0, 0.0, true);
    CHECK(estop == servort::SafetyState::FAULT_SAFE_BRAKE);
    CHECK(watchdog.fault_code() == servort::FaultCode::EMERGENCY_STOP);
    CHECK(watchdog.gate_torque(1.0) == 0.0);

    watchdog.reset();
    const servort::SafetyState range = watchdog.update(false, true, 99.0, 0.0, false);
    CHECK(range == servort::SafetyState::FAULT_SAFE_BRAKE);
    CHECK(watchdog.fault_code() == servort::FaultCode::SENSOR_RANGE);

    watchdog.reset();
    const servort::SafetyState speed = watchdog.update(false, true, 0.0, 1000.0, false);
    CHECK(speed == servort::SafetyState::FAULT_SAFE_BRAKE);
    CHECK(watchdog.fault_code() == servort::FaultCode::SENSOR_RANGE);
    return 0;
}

}  // namespace

int main() {
    int failures = 0;
    failures += test_step_response_settles_with_low_overshoot();
    failures += test_deadline_overrun_brakes_within_one_tick();
    failures += test_nan_encoder_brakes_immediately();
    failures += test_watchdog_starvation_brakes();
    failures += test_zero_allocations_in_step();
    failures += test_estop_and_range_faults();
    if (failures == 0) {
        std::printf("all servort core tests passed\n");
        return 0;
    }
    std::fprintf(stderr, "%d servort core test(s) failed\n", failures);
    return 1;
}
