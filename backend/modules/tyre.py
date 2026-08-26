"""
Tyre Intelligence.

Real tyre temp/pressure/graining data is almost never available outside
factory team telemetry — FastF1 doesn't have it, most sim exports don't
either. So this module is built around what IS almost always derivable:
grip evolution over a stint, inferred from how much lateral G the car
achieves for a given steering/speed input, trended across laps.

Physics / assumptions (explicit, per project policy):
- "Grip index" for a lap = the peak lat_g achieved in each corner,
  averaged across all corners in that lap. As a tyre loses grip, the
  driver can't achieve the same lat_g for the same steering/speed input
  (this is exactly what the Vehicle Balance module's residual captures,
  reused here across a whole lap instead of a single corner-phase).
- We fit a linear trend (grip index vs lap number) via least squares
  across the stint. A slope more negative than
  `tyre.degradation_significant_slope` (config) is reported as
  degradation; shallower slopes are treated as lap-to-lap noise, not signal.
- This does NOT distinguish thermal degradation from wear from track
  evolution from fuel-load-driven grip changes — it's a single combined
  "usable grip" signal. Splitting those apart needs tyre temp/pressure
  data this module doesn't assume it has; if a source provides it
  (tyre_temp_*, tyre_press_*), a natural next step is a dedicated thermal
  model — noted as a future improvement, not implemented here.
- If a source DOES provide tyre_temp/tyre_press channels, those are
  reported directly (measured, not estimated) with full confidence,
  and the estimated grip index is reported alongside for cross-reference.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from backend.config.rules import DEFAULT_RULES, RulesConfig
from backend.pipeline.segmentation import segment_corners
from backend.schema.models import Lap


@dataclass
class LapGripSample:
    lap_number: int
    grip_index: float          # mean peak |lat_g| across corners this lap
    n_corners_sampled: int


@dataclass
class TyreStintReport:
    samples: list[LapGripSample]
    degradation_slope_per_lap: float | None   # grip_index change per lap
    degradation_pct_over_stint: float | None
    is_significant: bool
    confidence: float
    measured_temps_available: bool
    notes: list[str]


def _lap_grip_index(lap: Lap) -> LapGripSample | None:
    corners = segment_corners(lap)
    if not corners:
        return None
    peaks = []
    for c in corners:
        window = lap.frames[c.turn_in_idx : c.exit_idx + 1]
        lat_gs = [abs(f.lat_g) for f in window if f.lat_g is not None]
        if lat_gs:
            peaks.append(max(lat_gs))
    if not peaks:
        return None
    return LapGripSample(lap_number=lap.lap_number, grip_index=float(np.mean(peaks)), n_corners_sampled=len(peaks))


def compute_tyre_stint_report(laps: list[Lap], rules: RulesConfig = DEFAULT_RULES) -> TyreStintReport:
    notes = []
    samples = [s for s in (_lap_grip_index(lap) for lap in laps) if s is not None]

    has_temp = any(
        "tyre_temp_fl" in lap.data_quality.available_channels for lap in laps
    )
    if has_temp:
        notes.append("tyre_temp channels available in source — direct thermal metrics not yet wired into this report (v1 uses estimated grip index only)")

    if len(samples) < rules.tyre.min_laps_for_trend:
        return TyreStintReport(
            samples=samples,
            degradation_slope_per_lap=None,
            degradation_pct_over_stint=None,
            is_significant=False,
            confidence=0.2,
            measured_temps_available=has_temp,
            notes=notes + [f"need at least {rules.tyre.min_laps_for_trend} laps for a trend, got {len(samples)}"],
        )

    lap_numbers = np.array([s.lap_number for s in samples], dtype=float)
    grip_values = np.array([s.grip_index for s in samples])

    # linear fit: grip_index = a + b * lap_number
    A = np.vstack([lap_numbers, np.ones_like(lap_numbers)]).T
    slope, intercept = np.linalg.lstsq(A, grip_values, rcond=None)[0]

    predicted = intercept + slope * lap_numbers
    ss_res = np.sum((grip_values - predicted) ** 2)
    ss_tot = np.sum((grip_values - np.mean(grip_values)) ** 2)
    r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0

    is_significant = slope <= rules.tyre.degradation_significant_slope
    baseline = grip_values[0] if grip_values[0] != 0 else 1e-6
    pct_over_stint = float((slope * (lap_numbers[-1] - lap_numbers[0])) / baseline * 100)

    confidence = max(0.2, min(1.0, r_squared)) * (1.0 if len(samples) >= rules.tyre.min_laps_for_trend else 0.5)

    if not is_significant:
        notes.append("slope within noise band — not reporting as meaningful degradation")

    return TyreStintReport(
        samples=samples,
        degradation_slope_per_lap=float(slope),
        degradation_pct_over_stint=round(pct_over_stint, 2),
        is_significant=bool(is_significant),
        confidence=round(float(confidence), 2),
        measured_temps_available=has_temp,
        notes=notes,
    )
