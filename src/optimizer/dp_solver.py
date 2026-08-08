"""
Dynamic programming solver for the per-lap energy deployment / active aero
problem.

Problem: choose, for every segment of the lap, a (deploy power, aero mode,
harvest?) action, to minimise total lap time, subject to:
  - battery SoC must stay within [min, max] bounds at all times
  - total electrical energy deployed over the lap <= regulatory cap
  - harvesting forces neutral (X-Mode) aero for that segment (hard rule)

State: (segment index, discretised battery SoC bucket, discretised speed
bucket). Speed has to be part of the DP state, not just SoC — otherwise the
optimizer can't see the actual consequence of its own choices on the entry
speed of the next segment. (An earlier version of this solver held entry
speed fixed to an external reference profile instead of putting it in the
state. That let some candidate actions look artificially cheap, and produced
a "optimal" policy that, once truly forward-simulated, was worse than a
simple fixed-fraction baseline. Kept as a documented lesson in
docs/model_notes.md rather than swept under the rug.)

With speed genuinely in the state, DP transitions are self-consistent by
construction: the search only ever proposes transitions that are physically
reachable, and optimal substructure holds.
"""

from dataclasses import dataclass

from src.config import VehicleConfig, SimConfig, VEHICLE, SIM
from src.energy.physics import AeroMode
from src.energy.battery import BatteryState
from src.track.segments import Segment, SegmentType
from src.simulator.segment_eval import eval_straight, eval_corner
from src.simulator.lap_sim import SegmentAction, LapResult, simulate_lap


DEPLOY_FRACTIONS = [0.0, 0.25, 0.5, 0.75, 1.0]
MAX_SPEED_MS = 115.0   # ~414 km/h, comfortably above real 2026 top speeds (Suzuka ~328 km/h observed)
BASELINE_DEPLOY_FRACTION = 0.35  # feasible given battery_capacity_mj < per-lap deploy cap


@dataclass
class DPResult:
    policy: list[SegmentAction]
    lap_result: LapResult
    baseline_lap_result: LapResult


def _baseline_policy(track: list[Segment]) -> list[SegmentAction]:
    """A simple, non-optimised reference policy: deploy at a fixed moderate
    fraction on every straight, harvest under braking into every corner.

    Note: battery_capacity_mj is deliberately smaller than the per-lap
    deploy cap (mirrors the real 2026 constraint — you can't deploy your
    full per-lap energy budget without harvesting partway through to
    replenish the store), so a "deploy at 100% everywhere, never harvest"
    baseline would be physically infeasible in one pass. This baseline
    deploys at a moderate fixed rate instead."""
    policy = []
    for seg in track:
        if seg.seg_type == SegmentType.STRAIGHT:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.X_MODE,
                                         deploy_kw=BASELINE_DEPLOY_FRACTION * VEHICLE.mgu_k_power_kw))
        else:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.Z_MODE,
                                         is_harvesting=seg.braking_zone))
    return policy


def _straight_candidates(seg: Segment, entry_speed: float, cfg: VehicleConfig, sim: SimConfig,
                          available_energy_mj: float):
    for frac in DEPLOY_FRACTIONS:
        deploy_kw = frac * cfg.mgu_k_power_kw
        for mode in (AeroMode.X_MODE, AeroMode.Z_MODE):
            t, v, energy_mj = eval_straight(seg, entry_speed, deploy_kw, mode, cfg, sim,
                                             available_energy_mj=available_energy_mj)
            action = SegmentAction(requested_aero_mode=mode, deploy_kw=deploy_kw, is_harvesting=False)
            yield action, t, v, energy_mj


def _corner_candidates(seg: Segment, entry_speed: float, cfg: VehicleConfig):
    for mode in (AeroMode.X_MODE, AeroMode.Z_MODE):
        for harvest in (False, True) if seg.braking_zone else (False,):
            t, v, energy_delta_mj = eval_corner(seg, entry_speed, mode, harvest, cfg)
            action = SegmentAction(requested_aero_mode=mode, deploy_kw=0.0, is_harvesting=harvest)
            yield action, t, v, energy_delta_mj


def solve_optimal_deployment(
    track: list[Segment],
    initial_soc_mj: float,
    cfg: VehicleConfig = VEHICLE,
    sim: SimConfig = SIM,
    n_soc_buckets: int | None = None,
    n_speed_buckets: int = 26,
    initial_speed_ms: float = 60.0,
) -> DPResult:
    n_soc = n_soc_buckets or sim.soc_discretisation_steps
    soc_lo = cfg.soc_min_fraction * cfg.battery_capacity_mj
    soc_hi = cfg.soc_max_fraction * cfg.battery_capacity_mj
    soc_width = (soc_hi - soc_lo) / (n_soc - 1)
    speed_width = MAX_SPEED_MS / (n_speed_buckets - 1)

    def soc_to_bucket(soc: float) -> int | None:
        idx = round((soc - soc_lo) / soc_width)
        return idx if 0 <= idx < n_soc else None

    def bucket_to_soc(idx: int) -> float:
        return soc_lo + idx * soc_width

    def speed_to_bucket(v: float) -> int:
        idx = round(v / speed_width)
        return min(max(idx, 0), n_speed_buckets - 1)

    def bucket_to_speed(idx: int) -> float:
        return idx * speed_width

    n_segments = len(track)
    INF = float("inf")
    n_states = n_soc * n_speed_buckets

    def state_idx(soc_b: int, speed_b: int) -> int:
        return soc_b * n_speed_buckets + speed_b

    # dp[stage][state] = (best_time, action, prev_state)
    dp = [[(INF, None, None) for _ in range(n_states)] for _ in range(n_segments + 1)]

    start_soc_b = soc_to_bucket(initial_soc_mj)
    start_speed_b = speed_to_bucket(initial_speed_ms)
    if start_soc_b is None:
        raise ValueError("initial_soc_mj outside configured battery bounds")
    dp[0][state_idx(start_soc_b, start_speed_b)] = (0.0, None, None)

    for stage, seg in enumerate(track):
        for soc_b in range(n_soc):
            for speed_b in range(n_speed_buckets):
                s_idx = state_idx(soc_b, speed_b)
                best_time, _, _ = dp[stage][s_idx]
                if best_time == INF:
                    continue

                current_soc = bucket_to_soc(soc_b)
                entry_speed = bucket_to_speed(speed_b)
                headroom_mj = max(0.0, current_soc - soc_lo)
                candidates = list(_straight_candidates(seg, entry_speed, cfg, sim, headroom_mj)
                                   if seg.seg_type == SegmentType.STRAIGHT
                                   else _corner_candidates(seg, entry_speed, cfg))

                for action, seg_time, exit_speed, energy_delta_mj in candidates:
                    new_soc = current_soc - energy_delta_mj
                    if new_soc < soc_lo - 1e-9 or new_soc > soc_hi + 1e-9:
                        continue  # infeasible: would violate battery bounds
                    new_soc_b = soc_to_bucket(new_soc)
                    if new_soc_b is None:
                        continue
                    new_speed_b = speed_to_bucket(exit_speed)
                    new_state = state_idx(new_soc_b, new_speed_b)
                    new_time = best_time + seg_time
                    if new_time < dp[stage + 1][new_state][0]:
                        dp[stage + 1][new_state] = (new_time, action, s_idx)

    final_times = [dp[n_segments][s][0] for s in range(n_states)]
    best_final_state = min(range(n_states), key=lambda s: final_times[s])
    if final_times[best_final_state] == INF:
        raise RuntimeError("No feasible deployment policy found within battery constraints")

    # Backtrack
    policy_rev: list[SegmentAction] = []
    state = best_final_state
    for stage in range(n_segments, 0, -1):
        _, action, prev_state = dp[stage][state]
        policy_rev.append(action)
        state = prev_state
    policy = list(reversed(policy_rev))

    initial_battery = BatteryState(soc_mj=initial_soc_mj, capacity_mj=cfg.battery_capacity_mj)
    lap_result = simulate_lap(track, policy, initial_battery, cfg, sim)

    deploy_cap_mj = cfg.max_deploy_energy_per_lap_mj
    if lap_result.energy_deployed_mj > deploy_cap_mj + 1e-6:
        raise RuntimeError(
            f"Optimal policy deploys {lap_result.energy_deployed_mj:.2f}MJ, "
            f"exceeding the {deploy_cap_mj:.2f}MJ per-lap regulatory cap. "
            f"Reduce battery_capacity_mj or tighten candidate deploy fractions."
        )

    baseline_policy = _baseline_policy(track)
    baseline_result = simulate_lap(track, baseline_policy, initial_battery, cfg, sim)

    return DPResult(policy=policy, lap_result=lap_result, baseline_lap_result=baseline_result)
