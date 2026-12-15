// Discrete-time brushless DC joint actuator model: rigid inertia with viscous
// friction and an external load disturbance torque. Semi-implicit Euler
// integration at a fixed tick makes step-response and disturbance-rejection
// simulations bit-for-bit deterministic. Pure ISO C++17, no heap in step().
#ifndef SERVORT_CORE_PLANT_MODEL_HPP
#define SERVORT_CORE_PLANT_MODEL_HPP

namespace servort {

struct PlantConfig {
    double inertia_kg_m2 = 0.01;
    double viscous_friction_nm_s = 0.02;
};

inline constexpr PlantConfig kDefaultPlantConfig{};

class PlantModel {
public:
    explicit PlantModel(const PlantConfig& config);
    void reset(double theta0_rad, double omega0_rad_s);
    void set_load_torque_nm(double load_torque_nm);

    // Advance one tick: J*domega = torque - b*omega - load; dtheta = omega.
    void step(double torque_nm, double dt_s);

    double theta_rad() const { return theta_; }
    double omega_rad_s() const { return omega_; }
    double load_torque_nm() const { return load_; }

private:
    PlantConfig config_;
    double theta_ = 0.0;
    double omega_ = 0.0;
    double load_ = 0.0;
};

}  // namespace servort

#endif  // SERVORT_CORE_PLANT_MODEL_HPP
