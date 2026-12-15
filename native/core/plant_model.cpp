#include "plant_model.hpp"

namespace servort {

PlantModel::PlantModel(const PlantConfig& config) : config_(config) {}

void PlantModel::reset(double theta0_rad, double omega0_rad_s) {
    theta_ = theta0_rad;
    omega_ = omega0_rad_s;
    load_ = 0.0;
}

void PlantModel::set_load_torque_nm(double load_torque_nm) { load_ = load_torque_nm; }

void PlantModel::step(double torque_nm, double dt_s) {
    const double acceleration =
        (torque_nm - config_.viscous_friction_nm_s * omega_ - load_) /
        config_.inertia_kg_m2;
    omega_ += acceleration * dt_s;  // semi-implicit Euler: stable at 1 kHz with the default PlantConfig
    theta_ += omega_ * dt_s;
}

}  // namespace servort
