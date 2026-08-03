from src.config import VEHICLE
from src.optimizer.dp_solver import solve_optimal_deployment
from src.optimizer.monte_carlo import run_monte_carlo
from src.track.segments import spa_like_track


def test_monte_carlo_produces_distribution_around_nominal():
    track = spa_like_track()
    dp_result = solve_optimal_deployment(track, initial_soc_mj=VEHICLE.battery_capacity_mj)
    summary = run_monte_carlo(track, dp_result.policy, initial_soc_mj=VEHICLE.battery_capacity_mj,
                               n_simulations=200)

    assert summary.std_lap_time_s > 0
    assert summary.p10_lap_time_s <= summary.mean_lap_time_s <= summary.p90_lap_time_s
    # Nominal (noise-free) DP result should sit close to the MC mean
    assert abs(summary.mean_lap_time_s - dp_result.lap_result.lap_time_s) < 2.0
