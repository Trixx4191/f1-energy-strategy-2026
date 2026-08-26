"""
Powertrain.

Analyzes gear/RPM usage and throttle behavior. Unlike Tyre/Brake, this
module genuinely needs the gear+rpm channels to say anything meaningful
— when they're missing (very common outside FastF1/factory data), it
reports low confidence and skips shift-specific metrics rather than
guessing.

Physics / assumptions (explicit, per project policy):
- "Coasting" = simultaneous near-zero throttle AND near-zero brake for a
  sustained window (thresholds from config). This is lift-and-coast or
  a genuine trail-off; the module doesn't try to distinguish intentional
  fuel-saving lift-and-coast from an over-cautious driver — that needs
  race-strategy context this module doesn't have.
- "Shift point" = any frame-to-frame change in `gear`. Shift RPM = the
  rpm at the frame just before the change. Whether a shift is "early" or
  "late" is judged against `powertrain.upshift_target_rpm` (config), not
  a hard redline — real drivers legitimately shift below redline for
  various reasons, so this is reported as an observation, not an error.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from backend.config.rules import DEFAULT_RULES, RulesConfig
from backend.schema.models import Lap


@dataclass
class ShiftEvent:
    frame_index: int
    distance: float | None
    from_gear: int
    to_gear: int
    rpm_at_shift: float | None
    is_upshift: bool


@dataclass
class CoastSegment:
    start_distance: float | None
    end_distance: float | None
    duration_s: float


@dataclass
class LapPowertrainReport:
    lap_number: int
    confidence: float
    shifts: list[ShiftEvent]
    early_upshifts: int          # shifted meaningfully below target RPM
    coast_segments: list[CoastSegment]
    total_coast_distance_m: float
    gear_usage_distance_m: dict[int, float]
    notes: list[str] = field(default_factory=list)


def compute_lap_powertrain_report(lap: Lap, rules: RulesConfig = DEFAULT_RULES) -> LapPowertrainReport:
    frames = lap.frames
    dq = lap.data_quality
    has_gear = "gear" in dq.available_channels
    has_rpm = "rpm" in dq.available_channels
    has_throttle = "throttle" in dq.available_channels
    has_brake = "brake" in dq.available_channels

    notes = []
    confidence = 1.0
    if not (has_gear and has_rpm):
        confidence = 0.15
        notes.append("gear and/or rpm channel unavailable — shift analysis skipped, this is common outside factory telemetry")

    shifts: list[ShiftEvent] = []
    early_upshifts = 0
    gear_usage_distance: dict[int, float] = {}

    if has_gear:
        gears = [f.gear for f in frames]
        distances = [f.distance for f in frames]
        rpms = [f.rpm for f in frames]

        for i in range(1, len(frames)):
            if gears[i] is not None and gears[i - 1] is not None and gears[i] != gears[i - 1]:
                is_up = gears[i] > gears[i - 1]
                rpm_at_shift = rpms[i - 1]
                shifts.append(
                    ShiftEvent(
                        frame_index=i,
                        distance=distances[i],
                        from_gear=gears[i - 1],
                        to_gear=gears[i],
                        rpm_at_shift=rpm_at_shift,
                        is_upshift=is_up,
                    )
                )
                if is_up and has_rpm and rpm_at_shift is not None:
                    if rpm_at_shift < rules.powertrain.upshift_target_rpm - 500:
                        early_upshifts += 1

        # distance traveled in each gear (trapezoidal on distance deltas)
        for i in range(1, len(frames)):
            g = gears[i - 1]
            if g is None or distances[i] is None or distances[i - 1] is None:
                continue
            gear_usage_distance[g] = gear_usage_distance.get(g, 0.0) + max(0.0, distances[i] - distances[i - 1])

    coast_segments: list[CoastSegment] = []
    total_coast_distance = 0.0
    if has_throttle and has_brake:
        throttle = np.array([f.throttle if f.throttle is not None else 0.0 for f in frames])
        brake = np.array([f.brake if f.brake is not None else 0.0 for f in frames])
        distances_arr = np.array([f.distance if f.distance is not None else 0.0 for f in frames])
        times_arr = np.array([f.t for f in frames])

        coasting = (throttle < rules.powertrain.coast_throttle_threshold_pct) & (
            brake < rules.powertrain.coast_brake_threshold_pct
        )
        start = None
        for i, flag in enumerate(coasting):
            if flag and start is None:
                start = i
            elif not flag and start is not None:
                if i - 1 > start:  # require more than a single-frame blip
                    seg_dist = distances_arr[i - 1] - distances_arr[start]
                    seg_dur = times_arr[i - 1] - times_arr[start]
                    coast_segments.append(CoastSegment(float(distances_arr[start]), float(distances_arr[i - 1]), float(seg_dur)))
                    total_coast_distance += seg_dist
                start = None
    else:
        confidence = min(confidence, 0.5)
        notes.append("throttle and/or brake channel unavailable — coast detection skipped")

    return LapPowertrainReport(
        lap_number=lap.lap_number,
        confidence=round(confidence, 2),
        shifts=shifts,
        early_upshifts=early_upshifts,
        coast_segments=coast_segments,
        total_coast_distance_m=round(total_coast_distance, 1),
        gear_usage_distance_m={k: round(v, 1) for k, v in gear_usage_distance.items()},
        notes=notes,
    )
