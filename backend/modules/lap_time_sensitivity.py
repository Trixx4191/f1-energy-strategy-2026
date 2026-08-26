"""
Lap-Time Sensitivity Decomposition.

Answers "why is lap B 0.18s slower than lap A" by attributing the total
time delta to specific corners and straights, using DISTANCE as the
alignment axis rather than time.

Why distance, not time: two laps on the same track share the same
corner *positions* in distance regardless of how fast either lap is —
corner 3's apex is always at the same distance-into-lap. Time-aligning
two laps of different pace would smear corner boundaries together. So:
1. Build time(distance) for each lap via interpolation.
2. Take corner boundaries (in distance) from a reference lap's
   segmentation — valid for the other lap too, since it's the same track.
3. delta_time in a segment = [time_B(end) - time_B(start)] - [time_A(end) - time_A(start)]
   i.e. how much longer B took to cover that same stretch of track.
4. Segments sum exactly to the total lap time delta (modulo interpolation
   error) — that's the sanity check the tests lean on.

This is honest about being a TIME decomposition, not a full causal model.
For each corner segment we ALSO report which driver-performance metrics
differed most between the two laps in that window (braking point, apex
speed, throttle pickup) as "associated factors" — described as
correlation, not asserted as causation. A real causal claim needs a
vehicle dynamics simulation this module doesn't attempt.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from backend.modules.driver_performance import compute_lap_driver_report
from backend.pipeline.segmentation import CornerSegment, segment_corners
from backend.schema.models import Lap


@dataclass
class SegmentDelta:
    segment_label: str            # "Corner 1", "Straight 1->2", etc.
    start_distance: float
    end_distance: float
    delta_time_s: float           # positive = lap_b slower than lap_a in this segment
    associated_factors: list[str]


@dataclass
class LapComparisonReport:
    lap_a_number: int
    lap_b_number: int
    lap_a_time: float | None
    lap_b_time: float | None
    total_delta_s: float | None
    segments: list[SegmentDelta]
    reconciliation_error_s: float   # sum(segment deltas) - total_delta, should be ~0


def _time_at_distance_fn(lap: Lap):
    distances = []
    times = []
    for f in lap.frames:
        if f.distance is not None:
            distances.append(f.distance)
            times.append(f.t)
    distances = np.array(distances)
    times = np.array(times)

    def time_at(d: float) -> float:
        return float(np.interp(d, distances, times))

    return time_at, (float(distances.min()), float(distances.max())) if len(distances) else (0.0, 0.0)


def compare_laps(lap_a: Lap, lap_b: Lap) -> LapComparisonReport:
    """lap_a = reference (e.g. best/previous lap), lap_b = the lap being explained."""
    corners_a = segment_corners(lap_a)
    corners_b = segment_corners(lap_b)  # own indices for lap_b -- must NOT reuse lap_a's frame indices
    frames_a = lap_a.frames
    dist_a = np.array([f.distance if f.distance is not None else 0.0 for f in frames_a])

    time_a, range_a = _time_at_distance_fn(lap_a)
    time_b, range_b = _time_at_distance_fn(lap_b)
    lo = max(range_a[0], range_b[0])
    hi = min(range_a[1], range_b[1])

    metrics_a = compute_lap_driver_report(lap_a, corners_a)
    metrics_b = compute_lap_driver_report(lap_b, corners_b)

    def delta_between(d_start: float, d_end: float) -> float:
        d_start = max(lo, d_start)
        d_end = min(hi, d_end)
        if d_end <= d_start:
            return 0.0
        dur_a = time_a(d_end) - time_a(d_start)
        dur_b = time_b(d_end) - time_b(d_start)
        return dur_b - dur_a

    segments: list[SegmentDelta] = []
    prev_end_distance = lo

    for c in corners_a:
        brake_dist = dist_a[c.braking_start_idx] if c.braking_start_idx is not None else dist_a[c.turn_in_idx]
        exit_dist = dist_a[c.exit_idx]

        # straight preceding this corner's braking zone
        if brake_dist > prev_end_distance:
            straight_delta = delta_between(prev_end_distance, brake_dist)
            segments.append(SegmentDelta(
                segment_label=f"Straight -> Corner {c.corner_index}",
                start_distance=round(prev_end_distance, 1),
                end_distance=round(brake_dist, 1),
                delta_time_s=round(straight_delta, 4),
                associated_factors=[],
            ))

        corner_delta = delta_between(brake_dist, exit_dist)

        # associated factors: compare driver metrics for this corner between laps
        ma = next((m for m in metrics_a if m.corner_index == c.corner_index), None)
        mb = next((m for m in metrics_b if m.corner_index == c.corner_index), None)
        factors = []
        if ma and mb:
            if ma.braking_point_distance is not None and mb.braking_point_distance is not None:
                diff = mb.braking_point_distance - ma.braking_point_distance
                if abs(diff) > 2.0:
                    direction = "later" if diff > 0 else "earlier"
                    factors.append(f"braked {abs(diff):.1f}m {direction}")
            if ma.min_speed_kmh is not None and mb.min_speed_kmh is not None:
                diff = mb.min_speed_kmh - ma.min_speed_kmh
                if abs(diff) > 1.0:
                    direction = "faster" if diff > 0 else "slower"
                    factors.append(f"apex speed {abs(diff):.1f} km/h {direction}")
            if ma.throttle_pickup_distance is not None and mb.throttle_pickup_distance is not None:
                diff = mb.throttle_pickup_distance - ma.throttle_pickup_distance
                if abs(diff) > 2.0:
                    direction = "later" if diff > 0 else "earlier"
                    factors.append(f"throttle pickup {abs(diff):.1f}m {direction}")

        segments.append(SegmentDelta(
            segment_label=f"Corner {c.corner_index}",
            start_distance=round(brake_dist, 1),
            end_distance=round(exit_dist, 1),
            delta_time_s=round(corner_delta, 4),
            associated_factors=factors,
        ))
        prev_end_distance = exit_dist

    # final straight after the last corner
    if hi > prev_end_distance:
        final_delta = delta_between(prev_end_distance, hi)
        segments.append(SegmentDelta(
            segment_label="Final straight",
            start_distance=round(prev_end_distance, 1),
            end_distance=round(hi, 1),
            delta_time_s=round(final_delta, 4),
            associated_factors=[],
        ))

    total_delta = (lap_b.lap_time - lap_a.lap_time) if (lap_a.lap_time and lap_b.lap_time) else None
    sum_segments = sum(s.delta_time_s for s in segments)
    reconciliation_error = (sum_segments - total_delta) if total_delta is not None else 0.0

    return LapComparisonReport(
        lap_a_number=lap_a.lap_number,
        lap_b_number=lap_b.lap_number,
        lap_a_time=lap_a.lap_time,
        lap_b_time=lap_b.lap_time,
        total_delta_s=round(total_delta, 4) if total_delta is not None else None,
        segments=segments,
        reconciliation_error_s=round(reconciliation_error, 4),
    )
