"""
Physics sanity-check layer.

Runs before any derived metric is trusted: flags telemetry frames whose
values fall outside physically plausible bounds for the configured
vehicle class. This exists to catch pipeline bugs (unit mix-ups, adapter
bugs, sensor glitches) rather than to model tyre physics — bounds come
from config (backend/config/rules.yaml), not from first-principles
derivation, and are deliberately generous so real edge-case driving
isn't mistaken for a bug.

Every module that reports a metric with a `confidence` field should
lower it when the underlying window overlaps a flagged frame.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.config.rules import DEFAULT_RULES, RulesConfig
from backend.schema.models import Lap


@dataclass
class PlausibilityFlag:
    frame_index: int
    field: str
    value: float
    bound: float
    message: str


def validate_lap(lap: Lap, rules: RulesConfig = DEFAULT_RULES) -> list[PlausibilityFlag]:
    bounds = rules.physics_bounds
    flags: list[PlausibilityFlag] = []

    for i, f in enumerate(lap.frames):
        if f.speed is not None and (f.speed < 0 or f.speed > bounds.max_speed_kmh):
            flags.append(PlausibilityFlag(
                i, "speed", f.speed, bounds.max_speed_kmh,
                f"speed {f.speed:.1f} km/h exceeds plausible max {bounds.max_speed_kmh} km/h",
            ))
        if f.lat_g is not None and abs(f.lat_g) > bounds.max_lat_g:
            flags.append(PlausibilityFlag(
                i, "lat_g", f.lat_g, bounds.max_lat_g,
                f"lat_g {f.lat_g:.2f} exceeds plausible max {bounds.max_lat_g}",
            ))
        if f.long_g is not None:
            if f.long_g < bounds.max_long_g_brake:
                flags.append(PlausibilityFlag(
                    i, "long_g", f.long_g, bounds.max_long_g_brake,
                    f"braking long_g {f.long_g:.2f} exceeds plausible max magnitude {bounds.max_long_g_brake}",
                ))
            elif f.long_g > bounds.max_long_g_accel:
                flags.append(PlausibilityFlag(
                    i, "long_g", f.long_g, bounds.max_long_g_accel,
                    f"accelerating long_g {f.long_g:.2f} exceeds plausible max {bounds.max_long_g_accel}",
                ))
        if f.steering_angle is not None and abs(f.steering_angle) > bounds.max_steering_angle_deg:
            flags.append(PlausibilityFlag(
                i, "steering_angle", f.steering_angle, bounds.max_steering_angle_deg,
                f"steering_angle {f.steering_angle:.1f} exceeds plausible max {bounds.max_steering_angle_deg}",
            ))

    return flags


def confidence_penalty(flags: list[PlausibilityFlag], start_idx: int, end_idx: int) -> float:
    """How much to subtract from a metric's confidence if its computation
    window [start_idx, end_idx] overlaps any flagged frame."""
    overlapping = [f for f in flags if start_idx <= f.frame_index <= end_idx]
    if not overlapping:
        return 0.0
    return min(0.5, 0.1 * len(overlapping))
