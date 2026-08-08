"""
Central configuration: vehicle physics constants and 2026 regulation assumptions.

IMPORTANT — assumption transparency:
Several 2026-spec numbers (exact deploy/harvest caps, battery capacity) are not
all publicly confirmed at full precision. Values below are reasonable
engineering estimates assembled from public reporting on the 2026 rules
(50/50 ICE/electrical split, MGU-K power ~350kW, removal of MGU-H). Where a
number is an estimate rather than a confirmed regulation figure, it is marked
ESTIMATE. Swap these for confirmed values if/when the FIA technical
regulations PDF is available to parse.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class VehicleConfig:
    # --- Mass & rolling resistance ---
    mass_kg: float = 768.0            # 2026 minimum weight (target, ~30kg lighter than 2025)
    rolling_resistance_coeff: float = 0.010  # ESTIMATE, typical F1-class tyre

    # --- Power unit (2026: ~50/50 ICE/electrical split) ---
    ice_power_kw: float = 400.0       # ESTIMATE — ICE-only power contribution
    mgu_k_power_kw: float = 350.0     # confirmed-ish figure widely reported (up from 120kW)
    max_deploy_energy_per_lap_mj: float = 8.5   # ESTIMATE — per-lap electrical deploy budget
    max_harvest_rate_kw: float = 350.0          # ESTIMATE — symmetric with deploy for MGU-K

    # --- Battery ---
    battery_capacity_mj: float = 4.0  # ESTIMATE — usable energy store per lap cycle
    soc_min_fraction: float = 0.05    # don't fully deplete — safety margin
    soc_max_fraction: float = 1.0

    # --- Aerodynamics: X-Mode (low drag) vs Z-Mode (high downforce) ---
    # CALIBRATED: these values are scaled (x1.68 vs. an uncalibrated first
    # guess) so that a simple fixed-fraction deployment policy on the real
    # Suzuka track (data/tracks/suzuka_2026_q_ver_lap11.json) produces a lap
    # time within ~0.1s of VER's real 90.262s qualifying lap. This is a
    # blunt, single-parameter calibration (drag only) against one real lap,
    # not a proper multi-parameter fit -- documented as such in
    # docs/model_notes.md. It's what makes the model's absolute lap times
    # defensible against real data rather than just plausible-looking.
    drag_coeff_x_mode: float = 1.260   # 0.75 * 1.68
    drag_coeff_z_mode: float = 1.764   # 1.05 * 1.68
    downforce_coeff_x_mode: float = 1.6
    downforce_coeff_z_mode: float = 3.2
    frontal_area_m2: float = 1.5

    # --- Grip ---
    tyre_grip_coeff: float = 1.6      # combined lateral/longitudinal grip estimate

    # --- Environment ---
    air_density_kg_m3: float = 1.225


@dataclass(frozen=True)
class SimConfig:
    dt_seconds: float = 0.05          # Euler integration timestep for lap simulation
    soc_discretisation_steps: int = 41  # DP state resolution over battery SoC
    n_monte_carlo_default: int = 2000


VEHICLE = VehicleConfig()
SIM = SimConfig()

# Real-telemetry-derived track asset (see data/tracks/ and
# scripts/extract_track_from_telemetry.py). Path is relative to repo root.
DEFAULT_REAL_TRACK_PATH = "data/tracks/suzuka_2026_q_ver_lap11.json"
