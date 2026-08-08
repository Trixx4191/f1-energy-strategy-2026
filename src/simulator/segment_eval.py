"""
Segment-level (time, exit_speed, energy_delta_mj) evaluators.

These are the building blocks the DP optimizer searches over. Separated from
lap_sim.py's full forward simulation so the optimizer can cheaply evaluate a
single segment under a candidate action without re-running the whole lap.
"""

from src.config import VehicleConfig, SimConfig, VEHICLE, SIM
from src.energy.physics import (
    AeroMode, drag_force_n, rolling_resistance_n,
    corner_speed_limit_ms, tractive_power_available_w,
)
from src.energy.battery import resolve_effective_aero_mode
from src.track.segments import Segment


def eval_straight(seg: Segment, entry_speed: float, deploy_kw: float,
                   requested_mode: AeroMode, cfg: VehicleConfig = VEHICLE,
                   sim: SimConfig = SIM, available_energy_mj: float | None = None) -> tuple[float, float, float]:
    """Returns (time_s, exit_speed_ms, energy_deployed_mj).

    If available_energy_mj is given, deploy power is capped in real time so
    the segment can never draw more electrical energy than the battery
    actually has available -- once the budget is exhausted, deploy power
    drops to zero for the remainder of the segment (ICE power continues).
    Without this, a segment's physics would silently assume full requested
    power regardless of stored energy, which is not physical and (as found
    during testing on a real track) can make an under-powered baseline
    policy look artificially fast by "spending" energy it doesn't have.
    """
    effective_mode = resolve_effective_aero_mode(requested_mode, is_harvesting=False)
    v = entry_speed
    distance_covered = 0.0
    t = 0.0
    energy_j = 0.0
    deploy_w_requested = max(0.0, deploy_kw) * 1000.0
    remaining_budget_j = available_energy_mj * 1e6 if available_energy_mj is not None else float("inf")

    while distance_covered < seg.length_m and t < 120.0:
        deploy_w = deploy_w_requested if remaining_budget_j > 0 else 0.0
        step_energy_j = deploy_w * sim.dt_seconds
        if step_energy_j > remaining_budget_j:
            deploy_w = remaining_budget_j / sim.dt_seconds if sim.dt_seconds > 0 else 0.0
            step_energy_j = remaining_budget_j

        drive_f = tractive_power_available_w(cfg.mgu_k_power_kw, cfg.ice_power_kw,
                                              deploy_w / 1000.0) / max(v, 1.0)
        drag_f = drag_force_n(v, effective_mode, cfg)
        roll_f = rolling_resistance_n(cfg)
        a = (drive_f - drag_f - roll_f) / cfg.mass_kg
        v = max(v + a * sim.dt_seconds, 1.0)
        distance_covered += v * sim.dt_seconds
        t += sim.dt_seconds
        energy_j += step_energy_j
        remaining_budget_j = max(0.0, remaining_budget_j - step_energy_j)

    return t, v, energy_j / 1e6


def eval_corner(seg: Segment, entry_speed: float, requested_mode: AeroMode,
                 harvest: bool, cfg: VehicleConfig = VEHICLE) -> tuple[float, float, float]:
    """Returns (time_s, exit_speed_ms, energy_delta_mj) — energy_delta negative if harvested."""
    effective_mode = resolve_effective_aero_mode(requested_mode, is_harvesting=harvest)
    corner_limit = corner_speed_limit_ms(seg.radius_m, effective_mode, cfg)

    energy_delta_mj = 0.0
    if harvest and entry_speed > corner_limit:
        ke_loss_j = 0.5 * cfg.mass_kg * (entry_speed ** 2 - corner_limit ** 2)
        brake_time_s = seg.length_m / max((entry_speed + corner_limit) / 2, 1.0)
        max_harvestable_j = cfg.max_harvest_rate_kw * 1000.0 * brake_time_s
        harvested_j = min(ke_loss_j, max_harvestable_j)
        energy_delta_mj = -harvested_j / 1e6

    exit_speed = min(entry_speed, corner_limit)
    avg_speed = max((entry_speed + exit_speed) / 2, 1.0)
    seg_time = seg.length_m / avg_speed
    return seg_time, exit_speed, energy_delta_mj
