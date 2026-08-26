"""
Typed config loader. Every module that needs a threshold or physical
constant pulls it from here instead of hardcoding it, so the engine can
be retuned for a different car class / track without touching code.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

_DEFAULT_PATH = Path(__file__).parent / "rules.yaml"


class PhysicsBounds(BaseModel):
    max_speed_kmh: float
    max_lat_g: float
    max_long_g_brake: float
    max_long_g_accel: float
    max_steering_angle_deg: float


class VehicleConfig(BaseModel):
    mass_kg: float
    wheelbase_m: float


class CornerDetectionConfig(BaseModel):
    steer_threshold_deg: float
    lat_g_threshold: float
    throttle_full_pct: float
    brake_threshold_pct: float


class VehicleBalanceConfig(BaseModel):
    understeer_threshold: float
    oversteer_threshold: float
    min_steer_for_calibration_deg: float


class TyreConfig(BaseModel):
    degradation_significant_slope: float
    min_laps_for_trend: int


class BrakeConfig(BaseModel):
    cooling_time_constant_s: float
    ambient_temp_c: float
    energy_per_degree_j_per_c: float
    fade_significant_drop_pct: float


class PowertrainConfig(BaseModel):
    redline_rpm: float
    upshift_target_rpm: float
    coast_throttle_threshold_pct: float
    coast_brake_threshold_pct: float


class RulesConfig(BaseModel):
    physics_bounds: PhysicsBounds
    vehicle: VehicleConfig
    corner_detection: CornerDetectionConfig
    vehicle_balance: VehicleBalanceConfig
    tyre: TyreConfig
    brake: BrakeConfig
    powertrain: PowertrainConfig

    @classmethod
    def load(cls, path: str | Path | None = None) -> "RulesConfig":
        p = Path(path) if path else _DEFAULT_PATH
        with open(p) as f:
            raw = yaml.safe_load(f)
        return cls(**raw)


# module-level default instance — modules can import this directly for
# convenience, or call RulesConfig.load(custom_path) for a session-specific override
DEFAULT_RULES = RulesConfig.load()
