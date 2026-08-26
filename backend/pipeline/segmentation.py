"""
Corner segmentation.

Detects braking zone / turn-in / apex / mid-corner / exit / full-throttle
phases purely from the shape of the telemetry (speed, steering angle,
lateral G) — no hardcoded corner positions, so this works on any track
and any source that provides at least speed + steering (or lat_g).

Algorithm (v1, deliberately simple + explainable):
1. Smooth speed and steering with Savitzky-Golay to kill sensor noise.
2. A corner region = wherever |steering_angle| exceeds a threshold
   (or, if steering is missing, wherever |lat_g| exceeds a threshold).
3. Within each corner region:
   - apex = point of minimum speed within the region
   - braking zone = from the last full-throttle point before the region
     to the point where brake pressure rises past threshold
   - turn-in = first point steering crosses the threshold
   - exit = last point steering is still above threshold
   - full throttle resumes = first point after exit where throttle > 95%
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from backend.schema.models import Lap


@dataclass
class CornerSegment:
    corner_index: int
    braking_start_idx: int | None
    turn_in_idx: int
    apex_idx: int
    exit_idx: int
    full_throttle_idx: int | None
    min_speed_kmh: float | None


STEER_THRESHOLD_DEG = 5.0
LAT_G_THRESHOLD = 0.5
THROTTLE_FULL = 95.0
BRAKE_THRESHOLD = 5.0


def _smooth(values: np.ndarray, window: int = 9, poly: int = 2) -> np.ndarray:
    n = len(values)
    if n < window:
        return values
    try:
        from scipy.signal import savgol_filter

        w = window if window % 2 == 1 else window + 1
        w = min(w, n if n % 2 == 1 else n - 1)
        if w <= poly:
            return values
        return savgol_filter(values, w, poly)
    except ImportError:
        return values


def segment_corners(lap: Lap) -> list[CornerSegment]:
    frames = lap.frames
    if not frames:
        return []

    steer = np.array([f.steering_angle if f.steering_angle is not None else 0.0 for f in frames])
    lat_g = np.array([f.lat_g if f.lat_g is not None else 0.0 for f in frames])
    speed = np.array([f.speed if f.speed is not None else 0.0 for f in frames])
    throttle = np.array([f.throttle if f.throttle is not None else 0.0 for f in frames])
    brake = np.array([f.brake if f.brake is not None else 0.0 for f in frames])

    steer_s = _smooth(np.abs(steer))
    speed_s = _smooth(speed)

    has_steering = any(f.steering_angle is not None for f in frames)
    if has_steering:
        in_corner = steer_s > STEER_THRESHOLD_DEG
    else:
        in_corner = np.abs(_smooth(lat_g)) > LAT_G_THRESHOLD

    # find contiguous True regions
    regions: list[tuple[int, int]] = []
    start = None
    for i, flag in enumerate(in_corner):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            regions.append((start, i - 1))
            start = None
    if start is not None:
        regions.append((start, len(in_corner) - 1))

    segments: list[CornerSegment] = []
    for corner_i, (turn_in_idx, exit_idx) in enumerate(regions):
        if exit_idx <= turn_in_idx:
            continue

        window = speed_s[turn_in_idx : exit_idx + 1]
        apex_offset = int(np.argmin(window))
        apex_idx = turn_in_idx + apex_offset
        min_speed = float(window[apex_offset])

        # braking start: walk backwards from turn-in to find where braking began
        braking_start_idx = None
        for i in range(turn_in_idx, max(turn_in_idx - 100, -1), -1):
            if brake[i] > BRAKE_THRESHOLD:
                braking_start_idx = i
            else:
                if braking_start_idx is not None:
                    break

        # full throttle resumption after exit
        full_throttle_idx = None
        for i in range(exit_idx, min(exit_idx + 100, len(throttle))):
            if throttle[i] > THROTTLE_FULL:
                full_throttle_idx = i
                break

        segments.append(
            CornerSegment(
                corner_index=corner_i + 1,
                braking_start_idx=braking_start_idx,
                turn_in_idx=turn_in_idx,
                apex_idx=apex_idx,
                exit_idx=exit_idx,
                full_throttle_idx=full_throttle_idx,
                min_speed_kmh=min_speed,
            )
        )

    return segments
