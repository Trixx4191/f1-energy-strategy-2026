from src.config import VEHICLE
from archive.optimizer_strategy_layer.optimizer.dp_solver import solve_optimal_deployment
from archive.optimizer_strategy_layer.optimizer.monte_carlo import run_monte_carlo
from src.track.segments import load_real_track
from src.config import DEFAULT_REAL_TRACK_PATH


def test_monte_carlo_produces_distribution_around_nominal():
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    dp_result = solve_optimal_deployment(track, initial_soc_mj=VEHICLE.battery_capacity_mj)
    summary = run_monte_carlo(track, dp_result.policy, initial_soc_mj=VEHICLE.battery_capacity_mj,
                               n_simulations=200)

    assert summary.std_lap_time_s > 0
    assert summary.p10_lap_time_s <= summary.mean_lap_time_s <= summary.p90_lap_time_s
    # Nominal (noise-free) DP result should sit close to the MC mean
    assert abs(summary.mean_lap_time_s - dp_result.lap_result.lap_time_s) < 2.0
