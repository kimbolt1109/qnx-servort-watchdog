#include "safety_watchdog.hpp"

#include <cmath>

namespace servort {

SafetyWatchdog::SafetyWatchdog(const WatchdogConfig& config) : config_(config) {}

void SafetyWatchdog::reset() {
    state_ = SafetyState::INIT;
    fault_code_ = FaultCode::NONE;
    state_ticks_ = 0;
    consecutive_overruns_ = 0;
    ticks_since_pulse_ = 0;
}

void SafetyWatchdog::latch_fault(FaultCode code) {
    state_ = SafetyState::FAULT_SAFE_BRAKE;
    fault_code_ = code;
}

SafetyState SafetyWatchdog::update(bool deadline_overrun, bool watchdog_pulse,
                                   double theta_rad, double omega_rad_s,
                                   bool emergency_stop) {
    if (state_ == SafetyState::FAULT_SAFE_BRAKE) {
        return state_;  // latched: never leaves the safe state without a reset
    }

    if (watchdog_pulse) {
        ticks_since_pulse_ = 0;
    } else {
        ++ticks_since_pulse_;
    }

    if (emergency_stop) {
        latch_fault(FaultCode::EMERGENCY_STOP);
        return state_;
    }
    if (!std::isfinite(theta_rad) || !std::isfinite(omega_rad_s)) {
        latch_fault(FaultCode::SENSOR_NAN);
        return state_;
    }
    if (theta_rad < config_.theta_min_rad || theta_rad > config_.theta_max_rad ||
        std::fabs(omega_rad_s) > config_.omega_limit_rad_s) {
        latch_fault(FaultCode::SENSOR_RANGE);
        return state_;
    }
    if (deadline_overrun) {
        ++consecutive_overruns_;
        if (consecutive_overruns_ >= config_.deadline_overrun_budget) {
            latch_fault(FaultCode::DEADLINE_OVERRUN);
            return state_;
        }
    } else {
        consecutive_overruns_ = 0;
    }
    if (ticks_since_pulse_ > config_.watchdog_timeout_ticks) {
        latch_fault(FaultCode::WATCHDOG_TIMEOUT);
        return state_;
    }

    ++state_ticks_;
    if (state_ == SafetyState::INIT && state_ticks_ >= config_.init_ticks) {
        state_ = SafetyState::ARMED;
        state_ticks_ = 0;
    } else if (state_ == SafetyState::ARMED && state_ticks_ >= config_.armed_ticks) {
        state_ = SafetyState::ACTIVE;
        state_ticks_ = 0;
    }
    return state_;
}

double SafetyWatchdog::gate_torque(double commanded_nm) const {
    if (state_ != SafetyState::ACTIVE) {
        return 0.0;
    }
    if (!std::isfinite(commanded_nm)) {
        return 0.0;
    }
    return commanded_nm;
}

const char* SafetyWatchdog::state_name() const {
    switch (state_) {
        case SafetyState::INIT:
            return "INIT";
        case SafetyState::ARMED:
            return "ARMED";
        case SafetyState::ACTIVE:
            return "ACTIVE";
        case SafetyState::FAULT_SAFE_BRAKE:
            return "FAULT_SAFE_BRAKE";
    }
    return "UNKNOWN";
}

}  // namespace servort
