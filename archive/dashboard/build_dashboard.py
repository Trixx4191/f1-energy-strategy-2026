"""
Regenerates dashboard/index.html from a fresh run of the optimizer + Monte
Carlo layer, baking the resulting data into the static HTML template.

Run:
    PYTHONPATH=$(pwd) python dashboard/build_dashboard.py
"""

import json
from pathlib import Path

from src.config import VEHICLE
from src.energy.battery import BatteryState
from archive.optimizer_strategy_layer.optimizer.dp_solver import solve_optimal_deployment, _baseline_policy
from archive.optimizer_strategy_layer.optimizer.monte_carlo import run_monte_carlo
from src.simulator.lap_sim import simulate_lap
from src.track.segments import load_real_track
from src.config import DEFAULT_REAL_TRACK_PATH

HERE = Path(__file__).parent


def build_data() -> dict:
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    initial_soc = VEHICLE.battery_capacity_mj
    result = solve_optimal_deployment(track, initial_soc_mj=initial_soc)
    baseline_policy = _baseline_policy(track)

    mc_opt = run_monte_carlo(track, result.policy, initial_soc_mj=initial_soc, n_simulations=1500, seed=1)
    mc_base = run_monte_carlo(track, baseline_policy, initial_soc_mj=initial_soc, n_simulations=1500, seed=2)

    segments = []
    cum_dist = 0
    for seg, action, t, spd, soc, eam in zip(
        track, result.policy, result.lap_result.segment_times_s,
        result.lap_result.speed_trace_ms, result.lap_result.soc_trace_mj,
        result.lap_result.effective_aero_modes,
    ):
        cum_dist += seg.length_m
        segments.append({
            "name": seg.name, "type": seg.seg_type.value, "length_m": seg.length_m,
            "cum_dist_m": cum_dist, "time_s": round(t, 3), "speed_kmh": round(spd * 3.6, 1),
            "soc_mj": round(soc, 3), "aero_mode": eam.value,
            "requested_mode": action.requested_aero_mode.value,
            "deploy_kw": round(action.deploy_kw, 1), "is_harvesting": action.is_harvesting,
        })

    battery = BatteryState(soc_mj=initial_soc, capacity_mj=VEHICLE.battery_capacity_mj)
    base_result = simulate_lap(track, baseline_policy, battery)
    baseline_segments = []
    cum_dist = 0
    for seg, t, spd, soc in zip(track, base_result.segment_times_s,
                                 base_result.speed_trace_ms, base_result.soc_trace_mj):
        cum_dist += seg.length_m
        baseline_segments.append({"cum_dist_m": cum_dist, "time_s": round(t, 3),
                                   "speed_kmh": round(spd * 3.6, 1), "soc_mj": round(soc, 3)})

    return {
        "lap_time_optimal": round(result.lap_result.lap_time_s, 3),
        "lap_time_baseline": round(result.baseline_lap_result.lap_time_s, 3),
        "gain_s": round(result.baseline_lap_result.lap_time_s - result.lap_result.lap_time_s, 3),
        "energy_deployed_mj": round(result.lap_result.energy_deployed_mj, 3),
        "energy_harvested_mj": round(result.lap_result.energy_harvested_mj, 3),
        "deploy_cap_mj": VEHICLE.max_deploy_energy_per_lap_mj,
        "battery_capacity_mj": VEHICLE.battery_capacity_mj,
        "segments": segments,
        "baseline_segments": baseline_segments,
        "mc_optimal": {
            "mean": round(mc_opt.mean_lap_time_s, 3), "std": round(mc_opt.std_lap_time_s, 3),
            "p10": round(mc_opt.p10_lap_time_s, 3), "p90": round(mc_opt.p90_lap_time_s, 3),
            "lap_times": [round(x, 3) for x in mc_opt.lap_times_s.tolist()],
        },
        "mc_baseline": {
            "mean": round(mc_base.mean_lap_time_s, 3), "std": round(mc_base.std_lap_time_s, 3),
            "p10": round(mc_base.p10_lap_time_s, 3), "p90": round(mc_base.p90_lap_time_s, 3),
            "lap_times": [round(x, 3) for x in mc_base.lap_times_s.tolist()],
        },
    }


def main():
    data = build_data()
    template = (HERE / "template.html").read_text()
    html = template.replace("__DATA_JSON__", json.dumps(data, separators=(",", ":")))
    (HERE / "index.html").write_text(html)
    print(f"Wrote {HERE / 'index.html'} ({len(html):,} bytes)")
    print(f"Gain over baseline: +{data['gain_s']:.3f}s")


if __name__ == "__main__":
    main()
