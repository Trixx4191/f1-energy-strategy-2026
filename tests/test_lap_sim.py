from src.config import VEHICLE
from src.energy.battery import BatteryState
from src.energy.physics import AeroMode
from src.simulator.lap_sim import SegmentAction, simulate_lap
from src.track.segments import spa_like_track


def _full_deploy_policy(track):
    from src.track.segments import SegmentType
    policy = []
    for seg in track:
        if seg.seg_type == SegmentType.STRAIGHT:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.X_MODE,
                                         deploy_kw=VEHICLE.mgu_k_power_kw))
        else:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.Z_MODE, is_harvesting=False))
    return policy


def _no_deploy_policy(track):
    from src.track.segments import SegmentType
    policy = []
    for seg in track:
        if seg.seg_type == SegmentType.STRAIGHT:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.X_MODE, deploy_kw=0.0))
        else:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.Z_MODE, is_harvesting=False))
    return policy


def test_lap_completes_with_positive_time():
    track = spa_like_track()
    policy = _full_deploy_policy(track)
    battery = BatteryState(soc_mj=VEHICLE.battery_capacity_mj, capacity_mj=VEHICLE.battery_capacity_mj)
    result = simulate_lap(track, policy, battery)
    assert result.lap_time_s > 0
    assert len(result.segment_times_s) == len(track)


def test_deploying_more_energy_is_never_slower():
    """More deployed energy should never produce a slower (or equal within
    tolerance) lap than deploying nothing, all else equal — a basic physical
    sanity check on the model. Uses an oversized test-only battery so the
    comparison isn't confounded by SoC-capacity infeasibility (the DP
    solver's job is exactly to manage that realistic constraint; see
    test_dp_solver.py)."""
    import dataclasses
    track = spa_like_track()
    roomy_cfg = dataclasses.replace(VEHICLE, battery_capacity_mj=100.0)
    battery_full = BatteryState(soc_mj=roomy_cfg.battery_capacity_mj, capacity_mj=roomy_cfg.battery_capacity_mj)

    full = simulate_lap(track, _full_deploy_policy(track), battery_full, cfg=roomy_cfg)
    none = simulate_lap(track, _no_deploy_policy(track), battery_full, cfg=roomy_cfg)

    assert full.lap_time_s < none.lap_time_s


def test_battery_never_exceeds_capacity_with_full_deploy():
    track = spa_like_track()
    battery = BatteryState(soc_mj=VEHICLE.battery_capacity_mj, capacity_mj=VEHICLE.battery_capacity_mj)
    result = simulate_lap(track, _full_deploy_policy(track), battery)
    assert all(soc <= VEHICLE.battery_capacity_mj + 1e-6 for soc in result.soc_trace_mj)
    assert all(soc >= VEHICLE.soc_min_fraction * VEHICLE.battery_capacity_mj - 1e-6
               for soc in result.soc_trace_mj)
