"""
Simulates one lap given a per-segment deployment/aero policy, and returns the
resulting lap time, speed trace, and battery trajectory.

Model summary (see docs/model_notes.md for the full writeup):
  - Straights: point-mass Euler integration. Tractive power = ICE + chosen
    electrical deploy; opposed by drag (mode-dependent) and rolling
    resistance. Speed integrates forward until the segment length is covered.
  - Corners: speed is capped at the physical corner-speed limit (grip +
    downforce, mode-dependent). If the car arrives faster than the limit, it
    must brake — that braking event is where harvesting happens. Per the
    2026 rule, harvesting forces effective aero to the neutral/X-Mode state
    for that segment regardless of what was requested.
"""

from dataclasses import dataclass, field

from src.config import VehicleConfig, SimConfig, VEHICLE, SIM
from src.energy.physics import AeroMode
from src.energy.battery import BatteryState, apply_energy_delta, resolve_effective_aero_mode
from src.track.segments import Segment, SegmentType
from src.simulator.segment_eval import eval_straight, eval_corner


@dataclass
class SegmentAction:
    """The strategic decision for one segment."""
    requested_aero_mode: AeroMode
    deploy_kw: float = 0.0       # electrical power requested on straights (0 if harvesting)
    is_harvesting: bool = False  # True => lift-off regen this segment (corners/braking zones only)


@dataclass
class LapResult:
    lap_time_s: float
    segment_times_s: list[float] = field(default_factory=list)
    speed_trace_ms: list[float] = field(default_factory=list)
    soc_trace_mj: list[float] = field(default_factory=list)
    effective_aero_modes: list[AeroMode] = field(default_factory=list)
    energy_deployed_mj: float = 0.0
    energy_harvested_mj: float = 0.0


def simulate_lap(
    track: list[Segment],
    policy: list[SegmentAction],
    initial_battery: BatteryState,
    cfg: VehicleConfig = VEHICLE,
    sim: SimConfig = SIM,
) -> LapResult:
    if len(track) != len(policy):
        raise ValueError("Policy must specify one action per track segment")

    battery = initial_battery
    entry_speed = 60.0  # m/s, arbitrary rolling-start entry speed for lap 1 modelling
    result = LapResult(lap_time_s=0.0)
    total_deployed = 0.0
    total_harvested = 0.0

    for seg, action in zip(track, policy):
        effective_mode = resolve_effective_aero_mode(action.requested_aero_mode, action.is_harvesting)
        result.effective_aero_modes.append(effective_mode)

        if seg.seg_type == SegmentType.STRAIGHT:
            headroom_mj = battery.soc_mj - cfg.soc_min_fraction * cfg.battery_capacity_mj
            t, v, energy_mj = eval_straight(seg, entry_speed, action.deploy_kw,
                                             action.requested_aero_mode, cfg, sim,
                                             available_energy_mj=max(0.0, headroom_mj))
            result.segment_times_s.append(t)
            entry_speed = v
            battery = apply_energy_delta(battery, delta_mj=energy_mj, cfg=cfg)
            total_deployed += max(0.0, energy_mj)

        else:  # CORNER
            seg_time, v, energy_delta_mj = eval_corner(seg, entry_speed, action.requested_aero_mode,
                                                         action.is_harvesting, cfg)
            if energy_delta_mj < 0:
                battery = apply_energy_delta(battery, delta_mj=energy_delta_mj, cfg=cfg)
                total_harvested += -energy_delta_mj
            result.segment_times_s.append(seg_time)
            entry_speed = v

        result.speed_trace_ms.append(entry_speed)
        result.soc_trace_mj.append(battery.soc_mj)

    result.lap_time_s = sum(result.segment_times_s)
    result.energy_deployed_mj = total_deployed
    result.energy_harvested_mj = total_harvested
    return result
