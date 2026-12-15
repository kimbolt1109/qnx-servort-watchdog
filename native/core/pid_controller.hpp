// Cascaded dual-loop servo controller: 200 Hz position outer loop over a
// 1 kHz velocity inner loop, with anti-windup back-calculation,
// derivative-on-measurement low-pass filtering, velocity/torque clamping and
// torque slew-rate limiting. Pure ISO C++17: no OS headers, no heap in step().
#ifndef SERVORT_CORE_PID_CONTROLLER_HPP
#define SERVORT_CORE_PID_CONTROLLER_HPP

namespace servort {

struct CascadeConfig {
    double outer_kp = 30.0;
    double outer_ki = 5.0;
    double outer_kd = 4.0;
    double outer_anti_windup_gain = 2.0;  // back-calculation 1/Tt [1/s]
    double inner_kp = 1.2;
    double inner_ki = 60.0;
    double inner_anti_windup_gain = 200.0;  // back-calculation 1/Tt [1/s]
    double velocity_limit_rad_s = 8.0;
    double torque_limit_nm = 2.0;
    double torque_slew_nm_per_s = 1000.0;
    double derivative_cutoff_hz = 100.0;
    double inner_dt_s = 0.001;  // 1 kHz inner velocity loop
    double outer_dt_s = 0.005;  // 200 Hz outer position loop
};

inline constexpr CascadeConfig kDefaultCascadeConfig{};

class PidController {
public:
    explicit PidController(const CascadeConfig& config);
    void reset();

    // Called at 1 kHz; outer_tick is true on each 200 Hz outer-loop tick.
    // Returns the torque command [Nm] after clamping and slew-rate limiting.
    // Non-finite inputs return 0.0 Nm defensively (the watchdog latches the fault).
    double step(double position_setpoint_rad, double theta_rad, double omega_rad_s,
                bool outer_tick);

    double torque_nm() const { return last_torque_; }
    double velocity_setpoint_rad_s() const { return velocity_setpoint_; }

private:
    CascadeConfig config_;
    double derivative_alpha_ = 0.0;
    double outer_integral_ = 0.0;
    double inner_integral_ = 0.0;
    double velocity_setpoint_ = 0.0;
    double prev_theta_ = 0.0;
    double filtered_dtheta_ = 0.0;
    double last_torque_ = 0.0;
    bool have_prev_theta_ = false;
};

}  // namespace servort

#endif  // SERVORT_CORE_PID_CONTROLLER_HPP
