"""
Brake Performance.

Estimates brake energy dissipation, a lumped thermal proxy (not a real
multi-body thermal model — see assumptions below), and detects fade by
tracking peak deceleration per corner across a stint.

Physics / assumptions (explicit, per project policy):
- Brake energy per braking zone ≈ the car's kinetic energy lost:
  ΔKE = 0.5 * mass * (v_entry² - v_exit²), using `vehicle.mass_kg` from
  config. This is the WHOLE car's kinetic energy change — it is NOT
  split per-corner or per-wheel (that needs brake bias data almost no
  source provides), so treat it as "total brake energy demanded", not
  "energy in the front-left disc".
- Thermal proxy: a simple lumped model — temperature rises proportional
  to energy in (`brake.energy_per_degree_j_per_c` from config) and cools
  exponentially between applications with time constant
  `brake.cooling_time_constant_s`, decaying toward `brake.ambient_temp_c`.
  This is a rough proxy for relative brake temperature trend across a
  stint, not a validated absolute temperature — don't quote it as "the
  disc is at 743°C," treat it as "brake temperature proxy is trending up."
- Fade detection: compares each corner's peak deceleration (already
  computed by driver_performance) across the stint against that corner's
  OWN first-lap baseline (not other corners — different corners have
  different natural deceleration). A drop greater than
  `brake.fade_significant_drop_pct` (config) under similar brake input is
  flagged. This deliberately does NOT try to separate "driver braked
  later/lighter" from "brakes are fading" — without brake pressure data
  we can't fully disambiguate; confidence reflects that.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from backend.config.rules import DEFAULT_RULES, RulesConfig
from backend.modules.driver_performance import compute_lap_driver_report
from backend.pipeline.segmentation import segment_corners
from backend.schema.models import Lap


@dataclass
class BrakingZoneEnergy:
    corner_index: int
    entry_speed_kmh: float
    exit_speed_kmh: float
    energy_kj: float
    thermal_proxy_c: float | None


@dataclass
class CornerFadeReport:
    corner_index: int
    baseline_decel_g: float
    laps_decel_g: list[float]
    max_drop_pct: float
    fade_detected: bool


@dataclass
class BrakeStintReport:
    zone_energy_by_lap: dict[int, list[BrakingZoneEnergy]]
    fade_by_corner: list[CornerFadeReport]
    confidence: float
    notes: list[str] = field(default_factory=list)


def compute_lap_brake_energy(lap: Lap, rules: RulesConfig = DEFAULT_RULES) -> list[BrakingZoneEnergy]:
    corners = segment_corners(lap)
    frames = lap.frames
    mass = rules.vehicle.mass_kg

    results = []
    running_temp = rules.brake.ambient_temp_c
    prev_t = frames[0].t if frames else 0.0

    for c in corners:
        if c.braking_start_idx is None:
            continue
        entry_speed = frames[c.braking_start_idx].speed or 0.0
        exit_speed = frames[c.apex_idx].speed or 0.0
        entry_ms = entry_speed / 3.6
        exit_ms = exit_speed / 3.6
        energy_j = 0.5 * mass * (entry_ms ** 2 - exit_ms ** 2)
        energy_kj = max(0.0, energy_j / 1000.0)

        # thermal proxy: cool since last event, then add this event's heat
        event_t = frames[c.braking_start_idx].t
        dt_since_last = max(0.0, event_t - prev_t)
        running_temp = rules.brake.ambient_temp_c + (running_temp - rules.brake.ambient_temp_c) * np.exp(
            -dt_since_last / rules.brake.cooling_time_constant_s
        )
        running_temp += (energy_j) / rules.brake.energy_per_degree_j_per_c
        prev_t = event_t

        results.append(
            BrakingZoneEnergy(
                corner_index=c.corner_index,
                entry_speed_kmh=entry_speed,
                exit_speed_kmh=exit_speed,
                energy_kj=round(energy_kj, 1),
                thermal_proxy_c=round(float(running_temp), 1),
            )
        )

    return results


def compute_brake_stint_report(laps: list[Lap], rules: RulesConfig = DEFAULT_RULES) -> BrakeStintReport:
    notes = []
    zone_energy_by_lap: dict[int, list[BrakingZoneEnergy]] = {}
    decel_by_corner: dict[int, list[float]] = {}

    for lap in laps:
        zone_energy_by_lap[lap.lap_number] = compute_lap_brake_energy(lap, rules)

        corners = segment_corners(lap)
        driver_metrics = compute_lap_driver_report(lap, corners)
        for m in driver_metrics:
            if m.peak_deceleration_g is not None:
                decel_by_corner.setdefault(m.corner_index, []).append(m.peak_deceleration_g)

    fade_reports = []
    for corner_index, decel_series in decel_by_corner.items():
        if len(decel_series) < 2:
            continue
        baseline = decel_series[0]  # first lap = baseline, assumed fresh brakes
        if baseline == 0:
            continue
        # peak_deceleration_g is negative; "drop" = magnitude reduction
        drops_pct = [(abs(baseline) - abs(d)) / abs(baseline) * 100 for d in decel_series]
        max_drop = max(drops_pct)
        fade_reports.append(
            CornerFadeReport(
                corner_index=corner_index,
                baseline_decel_g=baseline,
                laps_decel_g=decel_series,
                max_drop_pct=round(max_drop, 1),
                fade_detected=max_drop >= rules.brake.fade_significant_drop_pct,
            )
        )

    if not any(f.fade_detected for f in fade_reports):
        notes.append("no significant brake fade detected across stint")

    confidence = 0.6 if len(laps) >= 2 else 0.2
    notes.append("fade detection cannot fully separate driver input changes from actual brake fade without brake-pressure-split data")

    return BrakeStintReport(
        zone_energy_by_lap=zone_energy_by_lap,
        fade_by_corner=fade_reports,
        confidence=confidence,
        notes=notes,
    )
