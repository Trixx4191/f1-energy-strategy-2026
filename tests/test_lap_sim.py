from src.config import VEHICLE
from src.energy.battery import BatteryState
from src.energy.physics import AeroMode
from src.simulator.lap_sim import SegmentAction, simulate_lap
from src.track.segments import load_real_track
from src.config import DEFAULT_REAL_TRACK_PATH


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
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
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
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    roomy_cfg = dataclasses.replace(VEHICLE, battery_capacity_mj=100.0)
    battery_full = BatteryState(soc_mj=roomy_cfg.battery_capacity_mj, capacity_mj=roomy_cfg.battery_capacity_mj)

    full = simulate_lap(track, _full_deploy_policy(track), battery_full, cfg=roomy_cfg)
    none = simulate_lap(track, _no_deploy_policy(track), battery_full, cfg=roomy_cfg)

    assert full.lap_time_s < none.lap_time_s


def test_baseline_matches_real_lap_time_within_calibration_tolerance():
    """The whole 'real data' claim of this repo rests on this: does the
    calibrated model's baseline lap time land close to the real, observed
    VER Q11 lap (90.262s) on the real Suzuka track? Within 0.5s (~0.5%) is
    the bar -- tighter than that would be overfitting a single-parameter
    (drag-only) calibration to one lap."""
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    battery = BatteryState(soc_mj=VEHICLE.battery_capacity_mj, capacity_mj=VEHICLE.battery_capacity_mj)
    from src.simulator.baseline_policy import baseline_policy
    result = simulate_lap(track, baseline_policy(track), battery)
    REAL_LAP_TIME_S = 90.262
    assert abs(result.lap_time_s - REAL_LAP_TIME_S) < 0.5
