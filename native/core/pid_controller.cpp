#include "pid_controller.hpp"

#include <cmath>

namespace servort {
namespace {

double clamp_symmetric(double value, double limit) {
    if (value > limit) {
        return limit;
    }
    if (value < -limit) {
        return -limit;
    }
    return value;
}

}  // namespace

PidController::PidController(const CascadeConfig& config) : config_(config) {
    constexpr double kTwoPi = 6.283185307179586476925286766559;
    derivative_alpha_ =
        std::exp(-kTwoPi * config_.derivative_cutoff_hz * config_.outer_dt_s);
}

void PidController::reset() {
    outer_integral_ = 0.0;
    inner_integral_ = 0.0;
    velocity_setpoint_ = 0.0;
    prev_theta_ = 0.0;
    filtered_dtheta_ = 0.0;
    last_torque_ = 0.0;
    have_prev_theta_ = false;
}

double PidController::step(double position_setpoint_rad, double theta_rad,
                           double omega_rad_s, bool outer_tick) {
    if (!std::isfinite(position_setpoint_rad) || !std::isfinite(theta_rad) ||
        !std::isfinite(omega_rad_s)) {
        last_torque_ = 0.0;
        return 0.0;
    }

    if (outer_tick) {
        const double error = position_setpoint_rad - theta_rad;
        // Derivative-on-measurement with a first-order low-pass filter.
        double dtheta = 0.0;
        if (have_prev_theta_) {
            dtheta = (theta_rad - prev_theta_) / config_.outer_dt_s;
        }
        prev_theta_ = theta_rad;
        have_prev_theta_ = true;
        filtered_dtheta_ =
            derivative_alpha_ * filtered_dtheta_ + (1.0 - derivative_alpha_) * dtheta;

        const double raw = config_.outer_kp * error + outer_integral_ -
                           config_.outer_kd * filtered_dtheta_;
        const double limited = clamp_symmetric(raw, config_.velocity_limit_rad_s);
        // Anti-windup back-calculation: bleed the integrator toward saturation.
        outer_integral_ += (config_.outer_ki * error +
                            config_.outer_anti_windup_gain * (limited - raw)) *
                           config_.outer_dt_s;
        velocity_setpoint_ = limited;
    }

    const double velocity_error = velocity_setpoint_ - omega_rad_s;
    const double raw_torque = config_.inner_kp * velocity_error + inner_integral_;
    const double limited_torque = clamp_symmetric(raw_torque, config_.torque_limit_nm);
    inner_integral_ += (config_.inner_ki * velocity_error +
                        config_.inner_anti_windup_gain * (limited_torque - raw_torque)) *
                       config_.inner_dt_s;

    // Torque slew-rate limiting protects the drivetrain and the current loop.
    const double max_delta = config_.torque_slew_nm_per_s * config_.inner_dt_s;
    const double torque =
        last_torque_ + clamp_symmetric(limited_torque - last_torque_, max_delta);
    last_torque_ = torque;
    return torque;
}

}  // namespace servort
