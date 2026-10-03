"""
Demo: solve for the optimal per-segment energy deployment + active aero
policy on a REAL Suzuka lap (VER, 2026 Japanese GP Qualifying, extracted
from real telemetry), compare it to a fixed-fraction baseline, and
stress-test both under Monte Carlo wind/grip uncertainty.

Run:
    PYTHONPATH=$(pwd) python demo.py
"""

from src.config import VEHICLE
from archive.optimizer_strategy_layer.optimizer.dp_solver import solve_optimal_deployment, _baseline_policy
from archive.optimizer_strategy_layer.optimizer.monte_carlo import run_monte_carlo
from src.track.segments import load_real_track
from src.config import DEFAULT_REAL_TRACK_PATH


def main():
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    initial_soc = VEHICLE.battery_capacity_mj  # start the lap fully charged

    print(f"Track: {len(track)} segments, real Suzuka lap (VER, 2026 Japanese GP Qualifying)\n")

    result = solve_optimal_deployment(track, initial_soc_mj=initial_soc)

    print("=== DP-Optimal Policy ===")
    for seg, action, t in zip(track, result.policy, result.lap_result.segment_times_s):
        deploy_str = f"deploy={action.deploy_kw:6.1f}kW" if action.deploy_kw > 0 else "deploy=   0kW"
        harvest_str = "HARVEST" if action.is_harvesting else "       "
        print(f"  {seg.name:38s} | {action.requested_aero_mode.value:6s} | {deploy_str} | {harvest_str} | {t:5.2f}s")

    print(f"\nOptimal lap time:   {result.lap_result.lap_time_s:6.2f}s")
    print(f"Baseline lap time:  {result.baseline_lap_result.lap_time_s:6.2f}s")
    gain = result.baseline_lap_result.lap_time_s - result.lap_result.lap_time_s
    print(f"Gain over baseline: {gain:+.3f}s")
    print(f"Energy deployed:    {result.lap_result.energy_deployed_mj:.2f} MJ "
          f"(cap: {VEHICLE.max_deploy_energy_per_lap_mj:.2f} MJ)")
    print(f"Energy harvested:   {result.lap_result.energy_harvested_mj:.2f} MJ")

    print("\n=== Monte Carlo robustness (wind + grip noise, 1000 trials) ===")
    mc_optimal = run_monte_carlo(track, result.policy, initial_soc_mj=initial_soc, n_simulations=1000)
    mc_baseline = run_monte_carlo(track, _baseline_policy(track), initial_soc_mj=initial_soc,
                                   n_simulations=1000, seed=43)

    print(f"  DP-optimal:  mean={mc_optimal.mean_lap_time_s:6.2f}s  std={mc_optimal.std_lap_time_s:.3f}s  "
          f"P10-P90=[{mc_optimal.p10_lap_time_s:.2f}, {mc_optimal.p90_lap_time_s:.2f}]s")
    print(f"  Baseline:    mean={mc_baseline.mean_lap_time_s:6.2f}s  std={mc_baseline.std_lap_time_s:.3f}s  "
          f"P10-P90=[{mc_baseline.p10_lap_time_s:.2f}, {mc_baseline.p90_lap_time_s:.2f}]s")


if __name__ == "__main__":
    main()
