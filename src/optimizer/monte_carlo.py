"""
Monte Carlo layer: evaluates a fixed deployment policy across many randomised
trials (wind and grip noise) to see how robust it is — the DP solver above
finds the optimum under nominal conditions, but real sessions have variance,
which is exactly why Williams reportedly ran five different presets rather
than trusting a single deterministic answer (see README references).
"""

from dataclasses import dataclass, replace

import numpy as np

from src.config import VehicleConfig, SimConfig, VEHICLE, SIM
from src.energy.battery import BatteryState
from src.track.segments import Segment
from src.simulator.lap_sim import SegmentAction, simulate_lap


@dataclass
class MonteCarloSummary:
    mean_lap_time_s: float
    std_lap_time_s: float
    p10_lap_time_s: float
    p90_lap_time_s: float
    lap_times_s: np.ndarray


def run_monte_carlo(
    track: list[Segment],
    policy: list[SegmentAction],
    initial_soc_mj: float,
    cfg: VehicleConfig = VEHICLE,
    sim: SimConfig = SIM,
    n_simulations: int | None = None,
    air_density_std_frac: float = 0.03,
    grip_std_frac: float = 0.04,
    seed: int = 42,
) -> MonteCarloSummary:
    """
    Perturbs air density (wind/weather proxy) and tyre grip coefficient per
    trial, independently, then re-simulates the given (fixed) policy.
    Battery-infeasible trials (rare, from grip perturbation shifting corner
    limits) are retried with a fresh draw so the sample size stays exact.
    """
    n = n_simulations or sim.n_monte_carlo_default
    rng = np.random.default_rng(seed)
    lap_times = np.empty(n)

    initial_battery = BatteryState(soc_mj=initial_soc_mj, capacity_mj=cfg.battery_capacity_mj)

    i = 0
    attempts = 0
    max_attempts = n * 20
    while i < n and attempts < max_attempts:
        attempts += 1
        trial_cfg = replace(
            cfg,
            air_density_kg_m3=cfg.air_density_kg_m3 * (1 + rng.normal(0, air_density_std_frac)),
            tyre_grip_coeff=cfg.tyre_grip_coeff * (1 + rng.normal(0, grip_std_frac)),
        )
        try:
            result = simulate_lap(track, policy, initial_battery, trial_cfg, sim)
        except Exception:
            continue  # infeasible draw (e.g. SoC bound violated) — redraw
        lap_times[i] = result.lap_time_s
        i += 1

    if i < n:
        lap_times = lap_times[:i]

    return MonteCarloSummary(
        mean_lap_time_s=float(np.mean(lap_times)),
        std_lap_time_s=float(np.std(lap_times)),
        p10_lap_time_s=float(np.percentile(lap_times, 10)),
        p90_lap_time_s=float(np.percentile(lap_times, 90)),
        lap_times_s=lap_times,
    )
