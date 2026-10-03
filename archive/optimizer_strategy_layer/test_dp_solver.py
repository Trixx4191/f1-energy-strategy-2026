from src.config import VEHICLE
from src.energy.physics import AeroMode
from archive.optimizer_strategy_layer.optimizer.dp_solver import solve_optimal_deployment
from src.track.segments import load_real_track
from src.config import DEFAULT_REAL_TRACK_PATH


def test_dp_finds_feasible_policy():
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    result = solve_optimal_deployment(track, initial_soc_mj=VEHICLE.battery_capacity_mj)
    assert result.lap_result.lap_time_s > 0
    assert len(result.policy) == len(track)


def test_dp_respects_battery_bounds_throughout():
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    result = solve_optimal_deployment(track, initial_soc_mj=VEHICLE.battery_capacity_mj)
    soc_min = VEHICLE.soc_min_fraction * VEHICLE.battery_capacity_mj
    soc_max = VEHICLE.soc_max_fraction * VEHICLE.battery_capacity_mj
    for soc in result.lap_result.soc_trace_mj:
        assert soc_min - 1e-6 <= soc <= soc_max + 1e-6


def test_dp_respects_per_lap_deploy_cap():
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    result = solve_optimal_deployment(track, initial_soc_mj=VEHICLE.battery_capacity_mj)
    assert result.lap_result.energy_deployed_mj <= VEHICLE.max_deploy_energy_per_lap_mj + 1e-6


def test_dp_optimal_is_at_least_as_fast_as_baseline():
    """The whole point of the optimizer: it should never do worse than the
    fixed-fraction baseline it's benchmarked against."""
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    result = solve_optimal_deployment(track, initial_soc_mj=VEHICLE.battery_capacity_mj)
    assert result.lap_result.lap_time_s <= result.baseline_lap_result.lap_time_s + 1e-6


def test_harvesting_segments_never_report_active_aero_mode():
    """Enforces the regulation coupling end-to-end through the optimizer's
    chosen policy, not just the unit-level battery.py rule."""
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    result = solve_optimal_deployment(track, initial_soc_mj=VEHICLE.battery_capacity_mj)
    for action, effective_mode in zip(result.policy, result.lap_result.effective_aero_modes):
        if action.is_harvesting:
            assert effective_mode == AeroMode.X_MODE
