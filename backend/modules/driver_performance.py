"""
Driver Performance Engine.

For every corner (as segmented by pipeline.segmentation), compute the
braking / steering / throttle / racing-line metrics a race engineer
would pull up first. Every result carries a `confidence` derived from
DataQuality — e.g. steering-smoothness metrics get low confidence if
the source doesn't provide steering_angle at all.

Physics/assumptions (kept explicit — see project README for the same
policy applied to every module):
- "Trail braking duration" = time where brake pressure and steering
  angle are simultaneously above threshold, inside the corner window.
- "Peak deceleration" uses long_g directly when available, else is
  derived from the numerical derivative of speed (less accurate,
  flagged with lower confidence).
- "Steering smoothness" = inverse of the mean absolute second derivative
  of steering angle (jerk) — smoother inputs have less jerk.
- "Wheelspin estimate" needs wheel speed vs GPS/ground speed, which most
  sources don't provide; when unavailable we fall back to a throttle-vs-
  acceleration mismatch heuristic and flag confidence accordingly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from backend.pipeline.segmentation import CornerSegment
from backend.schema.models import Lap

BRAKE_THRESHOLD = 5.0
STEER_THRESHOLD_DEG = 5.0
THROTTLE_HESITATION_WINDOW = 5  # frames of near-zero throttle right after apex counted as hesitation


@dataclass
class CornerDriverMetrics:
    corner_index: int
    confidence: float

    # braking
    braking_point_distance: float | None
    peak_deceleration_g: float | None
    brake_release_rate: float | None       # %/s, how fast brake is released approaching apex
    trail_braking_duration_s: float | None

    # steering
    steering_smoothness: float | None       # higher = smoother (less jerk)
    steering_peak_velocity_deg_s: float | None
    steering_corrections: int | None        # count of direction reversals in steering rate

    # throttle
    throttle_pickup_distance: float | None  # distance from apex to first meaningful throttle application
    throttle_hesitation: bool | None
    throttle_aggression: float | None       # %/s average throttle application rate after pickup

    # racing line
    apex_distance: float | None
    min_speed_kmh: float | None

    notes: list[str] = field(default_factory=list)


def compute_lap_driver_report(lap: Lap, corners: list[CornerSegment]) -> list[CornerDriverMetrics]:
    frames = lap.frames
    dq = lap.data_quality
    has_steer = "steering_angle" in dq.available_channels
    has_long_g = "long_g" in dq.available_channels
    has_brake = "brake" in dq.available_channels
    has_throttle = "throttle" in dq.available_channels

    t = np.array([f.t for f in frames])
    distance = np.array([f.distance if f.distance is not None else 0.0 for f in frames])
    speed = np.array([f.speed if f.speed is not None else 0.0 for f in frames])
    steer = np.array([f.steering_angle if f.steering_angle is not None else 0.0 for f in frames])
    brake = np.array([f.brake if f.brake is not None else 0.0 for f in frames])
    throttle = np.array([f.throttle if f.throttle is not None else 0.0 for f in frames])
    long_g = np.array([f.long_g if f.long_g is not None else 0.0 for f in frames])

    results = []
    for c in corners:
        notes = []
        confidence = 1.0

        # --- braking ---
        braking_point_distance = None
        peak_decel = None
        brake_release_rate = None
        if c.braking_start_idx is not None and has_brake:
            braking_point_distance = float(distance[c.braking_start_idx])
            brake_window = brake[c.braking_start_idx : c.apex_idx + 1]
            if len(brake_window) > 1:
                dt = t[c.braking_start_idx + 1] - t[c.braking_start_idx]
                # release rate: slope of brake trace over final third approaching apex
                tail = brake_window[-max(3, len(brake_window) // 3):]
                if len(tail) > 1 and dt > 0:
                    brake_release_rate = float((tail[0] - tail[-1]) / (len(tail) * dt))
        else:
            confidence -= 0.3
            notes.append("no braking zone detected or brake channel unavailable")

        if has_long_g and c.braking_start_idx is not None:
            peak_decel = float(np.min(long_g[c.braking_start_idx : c.apex_idx + 1]))
        elif c.braking_start_idx is not None:
            # fallback: derive from speed derivative (less accurate)
            window = speed[c.braking_start_idx : c.apex_idx + 1]
            wt = t[c.braking_start_idx : c.apex_idx + 1]
            if len(window) > 1:
                dv = np.diff(window) / 3.6  # km/h -> m/s
                dtw = np.diff(wt)
                dtw[dtw == 0] = 1e-6
                accel = dv / dtw
                peak_decel = float(np.min(accel) / 9.81)
                confidence -= 0.15
                notes.append("peak deceleration derived from speed trace, not long_g (lower confidence)")

        # --- trail braking: overlap of brake-on and steering-on inside corner window ---
        trail_braking_duration_s = None
        if has_brake and has_steer:
            corner_slice = slice(c.turn_in_idx, c.exit_idx + 1)
            overlap = (brake[corner_slice] > BRAKE_THRESHOLD) & (np.abs(steer[corner_slice]) > STEER_THRESHOLD_DEG)
            trail_braking_duration_s = float(np.sum(overlap) / (len(frames) / (t[-1] - t[0] + 1e-9)))
        else:
            confidence -= 0.15

        # --- steering ---
        steering_smoothness = None
        steering_peak_velocity = None
        steering_corrections = None
        if has_steer:
            corner_slice = slice(c.turn_in_idx, c.exit_idx + 1)
            steer_window = steer[corner_slice]
            t_window = t[corner_slice]
            if len(steer_window) > 2:
                dt_arr = np.diff(t_window)
                dt_arr[dt_arr == 0] = 1e-6
                steer_rate = np.diff(steer_window) / dt_arr
                steering_peak_velocity = float(np.max(np.abs(steer_rate)))
                if len(steer_rate) > 1:
                    jerk = np.diff(steer_rate) / dt_arr[1:]
                    mean_abs_jerk = float(np.mean(np.abs(jerk))) if len(jerk) else 0.0
                    steering_smoothness = 1.0 / (1.0 + mean_abs_jerk / 100.0)
                    # count sign reversals in steering rate as "corrections"
                    signs = np.sign(steer_rate)
                    signs = signs[signs != 0]
                    steering_corrections = int(np.sum(np.diff(signs) != 0)) if len(signs) > 1 else 0
        else:
            confidence -= 0.3
            notes.append("steering_angle unavailable — steering metrics skipped")

        # --- throttle ---
        throttle_pickup_distance = None
        throttle_hesitation = None
        throttle_aggression = None
        if has_throttle:
            post_apex = throttle[c.apex_idx : c.exit_idx + 1]
            post_apex_dist = distance[c.apex_idx : c.exit_idx + 1]
            pickup_rel_idx = next((i for i, v in enumerate(post_apex) if v > 10.0), None)
            if pickup_rel_idx is not None:
                throttle_pickup_distance = float(post_apex_dist[pickup_rel_idx] - distance[c.apex_idx])
                throttle_hesitation = pickup_rel_idx > THROTTLE_HESITATION_WINDOW
                if c.full_throttle_idx is not None and c.full_throttle_idx > c.apex_idx:
                    span = throttle[c.apex_idx : c.full_throttle_idx + 1]
                    tspan = t[c.apex_idx : c.full_throttle_idx + 1]
                    if len(span) > 1 and (tspan[-1] - tspan[0]) > 0:
                        throttle_aggression = float((span[-1] - span[0]) / (tspan[-1] - tspan[0]))
        else:
            confidence -= 0.2
            notes.append("throttle unavailable — throttle metrics skipped")

        results.append(
            CornerDriverMetrics(
                corner_index=c.corner_index,
                confidence=max(0.0, round(confidence, 2)),
                braking_point_distance=braking_point_distance,
                peak_deceleration_g=peak_decel,
                brake_release_rate=brake_release_rate,
                trail_braking_duration_s=trail_braking_duration_s,
                steering_smoothness=steering_smoothness,
                steering_peak_velocity_deg_s=steering_peak_velocity,
                steering_corrections=steering_corrections,
                throttle_pickup_distance=throttle_pickup_distance,
                throttle_hesitation=throttle_hesitation,
                throttle_aggression=throttle_aggression,
                apex_distance=float(distance[c.apex_idx]),
                min_speed_kmh=c.min_speed_kmh,
                notes=notes,
            )
        )

    return results


@dataclass
class CornerConsistency:
    corner_index: int
    n_laps: int
    braking_point_std_m: float | None
    apex_speed_std_kmh: float | None
    steering_corrections_mean: float | None


def compute_consistency_report(
    per_lap_metrics: list[list[CornerDriverMetrics]],
) -> list[CornerConsistency]:
    """
    per_lap_metrics: one compute_lap_driver_report() result per lap, laps
    must all have the same corner count/order (true for repeated laps of
    the same track).
    """
    if not per_lap_metrics:
        return []

    n_corners = len(per_lap_metrics[0])
    results = []
    for corner_i in range(n_corners):
        braking_points = [
            lap_metrics[corner_i].braking_point_distance
            for lap_metrics in per_lap_metrics
            if lap_metrics[corner_i].braking_point_distance is not None
        ]
        apex_speeds = [
            lap_metrics[corner_i].min_speed_kmh
            for lap_metrics in per_lap_metrics
            if lap_metrics[corner_i].min_speed_kmh is not None
        ]
        corrections = [
            lap_metrics[corner_i].steering_corrections
            for lap_metrics in per_lap_metrics
            if lap_metrics[corner_i].steering_corrections is not None
        ]

        results.append(
            CornerConsistency(
                corner_index=per_lap_metrics[0][corner_i].corner_index,
                n_laps=len(per_lap_metrics),
                braking_point_std_m=float(np.std(braking_points)) if len(braking_points) > 1 else None,
                apex_speed_std_kmh=float(np.std(apex_speeds)) if len(apex_speeds) > 1 else None,
                steering_corrections_mean=float(np.mean(corrections)) if corrections else None,
            )
        )

    return results
