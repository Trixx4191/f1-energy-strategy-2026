"""
Simplified longitudinal vehicle dynamics.

This is intentionally a point-mass, power-balance model — enough to make
deploy/harvest and aero-mode tradeoffs physically meaningful (drag scales
with v^2 and with aero mode; corner speed scales with downforce), without
duplicating a full multibody vehicle-dynamics simulator (that's a separate,
complementary project).
"""

import math
from enum import Enum

from src.config import VehicleConfig


class AeroMode(Enum):
    X_MODE = "x_mode"   # low drag, low downforce — straights
    Z_MODE = "z_mode"   # high drag, high downforce — corners


def drag_force_n(speed_ms: float, mode: AeroMode, cfg: VehicleConfig) -> float:
    cd = cfg.drag_coeff_x_mode if mode == AeroMode.X_MODE else cfg.drag_coeff_z_mode
    return 0.5 * cfg.air_density_kg_m3 * cd * cfg.frontal_area_m2 * speed_ms ** 2


def downforce_n(speed_ms: float, mode: AeroMode, cfg: VehicleConfig) -> float:
    cl = cfg.downforce_coeff_x_mode if mode == AeroMode.X_MODE else cfg.downforce_coeff_z_mode
    return 0.5 * cfg.air_density_kg_m3 * cl * cfg.frontal_area_m2 * speed_ms ** 2


def rolling_resistance_n(cfg: VehicleConfig) -> float:
    return cfg.rolling_resistance_coeff * cfg.mass_kg * 9.81


def corner_speed_limit_ms(radius_m: float, mode: AeroMode, cfg: VehicleConfig) -> float:
    """
    Max cornering speed such that required lateral force <= available grip
    (tyre friction + downforce-derived grip). Downforce grows with v^2, so
    this is solved iteratively (fixed point), not in closed form.
    """
    if math.isinf(radius_m):
        return math.inf

    v = 40.0  # initial guess (m/s)
    for _ in range(50):
        df = downforce_n(v, mode, cfg)
        max_lateral_force = cfg.tyre_grip_coeff * (cfg.mass_kg * 9.81 + df)
        v_new = math.sqrt(max_lateral_force * radius_m / cfg.mass_kg)
        if abs(v_new - v) < 1e-4:
            v = v_new
            break
        v = v_new
    return v


def tractive_power_available_w(mgu_k_power_kw: float, ice_power_kw: float,
                                deploy_kw: float) -> float:
    """
    ICE power is always available. `deploy_kw` (0 <= deploy_kw <= mgu_k_power_kw)
    is the electrical power the driver/strategy chooses to add this instant.
    """
    deploy_kw = max(0.0, min(deploy_kw, mgu_k_power_kw))
    return (ice_power_kw + deploy_kw) * 1000.0
