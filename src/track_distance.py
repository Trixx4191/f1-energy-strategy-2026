"""
Bridges the existing Segment-list track model (src/track/segments.py) to
the plan's continuous distance-grid representation (S1: s, kappa(s),
X-mode legal zones).

LIMITATION (documented, not silent): this repo's real-telemetry extraction
(scripts/extract_track_from_telemetry.py) only keeps corner apex speed and
segment length, not the raw GPS trace -- so kappa(s) here is PIECEWISE
CONSTANT per corner segment (one radius per corner, inverted from its one
known apex speed), not a continuously-varying curvature computed from
smoothed GPS per the plan's S1.2. A true kappa(s) requires extending the
extractor to also dump the raw distance/X/Y (or distance/speed) trace at
GPS resolution -- flagged as a follow-up in docs/plan_reconciliation.md,
not implemented here since the raw telemetry file isn't available in this
repo's committed assets.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.track.segments import Segment, SegmentType


@dataclass
class DistanceGrid:
    s: list[float]
    kappa: list[float]          # 1/m, 0.0 on straights
    x_zone_legal: list[bool]    # True where X-mode may legally be requested
    segment_index: list[int]    # which source Segment each grid point falls in


def build_distance_grid(track: list[Segment], delta_s: float = 2.0) -> DistanceGrid:
    """
    Resamples the segment list onto a uniform s-grid at delta_s spacing
    (S1.1/S12.1 default). X-mode is legal on straights only, matching the
    regs (illegal in corners and braking zones, S11.3) -- a conservative
    default until real per-circuit X-zone annotation is available (plan's
    Finding: X-mode zone mapping is itself a HIGH-risk item requiring
    manual annotation from telemetry).
    """
    s_grid: list[float] = []
    kappa: list[float] = []
    x_legal: list[bool] = []
    seg_idx: list[int] = []

    s0 = 0.0
    for idx, seg in enumerate(track):
        n_steps = max(1, round(seg.length_m / delta_s))
        step = seg.length_m / n_steps
        is_corner = seg.seg_type == SegmentType.CORNER
        k = (1.0 / seg.radius_m) if (is_corner and seg.radius_m not in (0.0, float("inf"))) else 0.0
        legal = not is_corner and not seg.braking_zone
        for i in range(n_steps):
            s_grid.append(s0 + i * step)
            kappa.append(k)
            x_legal.append(legal)
            seg_idx.append(idx)
        s0 += seg.length_m

    return DistanceGrid(s=s_grid, kappa=kappa, x_zone_legal=x_legal, segment_index=seg_idx)
