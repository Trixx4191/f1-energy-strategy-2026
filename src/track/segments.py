"""
Track segmentation model.

A lap is represented as an ordered list of Segments — straights and corners.
This is deliberately simplified relative to full centerline/curvature telemetry
(that belongs to the companion vehicle-dynamics/lap-sim project). Here, each
corner is characterised by a single geometric radius, which is enough to
compute a corner speed limit as a function of grip and downforce — the
resolution needed for an energy/aero deployment decision, not a racing line.
"""

from dataclasses import dataclass
from enum import Enum
import math


class SegmentType(Enum):
    STRAIGHT = "straight"
    CORNER = "corner"


@dataclass(frozen=True)
class Segment:
    name: str
    seg_type: SegmentType
    length_m: float
    radius_m: float = math.inf   # inf for straights; meters for corners
    braking_zone: bool = False   # True if the driver brakes into this segment


def spa_like_track() -> list[Segment]:
    """
    A SYNTHETIC track loosely modelled on a Spa-Francorchamps-style layout —
    kept only as an illustrative fallback / test fixture. For real analysis,
    use load_real_track(), which builds a track from actual 2026 telemetry.
    Not real circuit data — do not use this for anything presented as a
    real result.
    """
    return [
        Segment("Turn 1 (La Source, tight hairpin)", SegmentType.CORNER, length_m=60, radius_m=25, braking_zone=True),
        Segment("Kemmel Straight", SegmentType.STRAIGHT, length_m=1650),
        Segment("Les Combes (chicane)", SegmentType.CORNER, length_m=90, radius_m=45, braking_zone=True),
        Segment("Malmedy/Rivage link", SegmentType.STRAIGHT, length_m=300),
        Segment("Rivage", SegmentType.CORNER, length_m=110, radius_m=70),
        Segment("Pouhon (fast double-apex)", SegmentType.CORNER, length_m=180, radius_m=150),
        Segment("Fagnes link", SegmentType.STRAIGHT, length_m=400),
        Segment("Campus", SegmentType.CORNER, length_m=80, radius_m=55, braking_zone=True),
        Segment("Stavelot", SegmentType.CORNER, length_m=140, radius_m=110),
        Segment("Blanchimont (very fast)", SegmentType.CORNER, length_m=250, radius_m=280),
        Segment("Main Straight (to Bus Stop)", SegmentType.STRAIGHT, length_m=950),
        Segment("Bus Stop Chicane", SegmentType.CORNER, length_m=70, radius_m=30, braking_zone=True),
    ]


def _radius_for_apex_speed(apex_speed_ms: float, cfg) -> float:
    """
    Inverts corner_speed_limit_ms() by bisection: finds the corner radius
    whose physical speed limit (grip + speed-dependent downforce, per this
    repo's own physics model) matches a real, telemetry-observed apex speed.
    This is what makes the real-track loader self-consistent with the rest
    of the simulator, rather than bolting on a separate ad-hoc formula.
    """
    from src.energy.physics import corner_speed_limit_ms, AeroMode

    lo, hi = 1.0, 2000.0
    for _ in range(60):
        mid = (lo + hi) / 2
        v = corner_speed_limit_ms(mid, AeroMode.Z_MODE, cfg)
        if v < apex_speed_ms:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def load_real_track(path: str, cfg=None) -> list[Segment]:
    """
    Loads a track built from REAL 2026 F1 telemetry (speed vs. distance),
    sourced from the TracingInsights/2026 public data archive (itself built
    on FastF1 + official timing). See data/tracks/*.json for the specific
    session, driver, and lap this was extracted from, and
    scripts/extract_track_from_telemetry.py for the exact extraction code
    (corner-apex detection via scipy.signal.find_peaks on the smoothed
    speed-distance trace).

    Straight lengths and corner positions are real, observed values.
    Corner *radius* is not directly in the telemetry — it's derived by
    inverting this repo's own corner-speed-limit physics against the real
    observed apex speed, so the whole model stays internally consistent.
    """
    import json
    from src.config import VEHICLE
    from src.energy.physics import AeroMode

    cfg = cfg or VEHICLE
    with open(path) as f:
        asset = json.load(f)

    segments = []
    for s in asset["segments"]:
        if s["seg_type"] == "straight":
            segments.append(Segment(s["name"], SegmentType.STRAIGHT, length_m=s["length_m"]))
        else:
            apex_speed_ms = s["apex_speed_kmh"] / 3.6
            radius = _radius_for_apex_speed(apex_speed_ms, cfg)
            segments.append(Segment(s["name"], SegmentType.CORNER, length_m=s["length_m"],
                                     radius_m=radius, braking_zone=s.get("braking_zone", False)))
    return segments


def total_length_m(track: list[Segment]) -> float:
    return sum(s.length_m for s in track)
