// Deterministic safety watchdog state machine: INIT -> ARMED -> ACTIVE ->
// FAULT_SAFE_BRAKE. Tracks deadline overruns, watchdog pulse misses, sensor
// range/NaN faults and emergency stop. A fault latches FAULT_SAFE_BRAKE in
// the tick its condition is met (deadline: after the configured consecutive
// overrun budget, default 1; watchdog: after the configured tick timeout),
// and gate_torque() forces 0.0 Nm outside ACTIVE.
// Pure ISO C++17: no OS headers, no heap in update().
#ifndef SERVORT_CORE_SAFETY_WATCHDOG_HPP
#define SERVORT_CORE_SAFETY_WATCHDOG_HPP

namespace servort {

enum class SafetyState { INIT, ARMED, ACTIVE, FAULT_SAFE_BRAKE };

enum class FaultCode {
    NONE,
    DEADLINE_OVERRUN,
    WATCHDOG_TIMEOUT,
    SENSOR_NAN,
    SENSOR_RANGE,
    EMERGENCY_STOP
};

struct WatchdogConfig {
    int init_ticks = 2;               // healthy INIT ticks before ARMED
    int armed_ticks = 3;              // healthy ARMED ticks before ACTIVE
    int deadline_overrun_budget = 1;  // fault latches when consecutive overruns reach this count (1 = first overrun brakes)
    int watchdog_timeout_ticks = 40;  // fault when ticks since last pulse exceed this (40 ticks at the assumed 1 kHz tick)
    double theta_min_rad = -3.2;
    double theta_max_rad = 3.2;
    double omega_limit_rad_s = 25.0;
};

inline constexpr WatchdogConfig kDefaultWatchdogConfig{};

class SafetyWatchdog {
public:
    explicit SafetyWatchdog(const WatchdogConfig& config);
    void reset();

    // Feed one 1 kHz control tick of observations; returns the state after
    // this tick. Faults latch FAULT_SAFE_BRAKE in the tick their condition
    // is met (see budget/timeout in WatchdogConfig).
    SafetyState update(bool deadline_overrun, bool watchdog_pulse, double theta_rad,
                       double omega_rad_s, bool emergency_stop);

    SafetyState state() const { return state_; }
    FaultCode fault_code() const { return fault_code_; }
    bool is_braked() const { return state_ == SafetyState::FAULT_SAFE_BRAKE; }
    int ticks_since_watchdog_pulse() const { return ticks_since_pulse_; }

    // Torque gate: only ACTIVE passes commanded torque; all other states 0.0 Nm.
    double gate_torque(double commanded_nm) const;
    const char* state_name() const;

private:
    WatchdogConfig config_;
    SafetyState state_ = SafetyState::INIT;
    FaultCode fault_code_ = FaultCode::NONE;
    int state_ticks_ = 0;
    int consecutive_overruns_ = 0;
    int ticks_since_pulse_ = 0;

    void latch_fault(FaultCode code);
};

}  // namespace servort

#endif  // SERVORT_CORE_SAFETY_WATCHDOG_HPP
