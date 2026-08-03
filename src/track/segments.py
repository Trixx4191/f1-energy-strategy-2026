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
    A synthetic track loosely modelled on a Spa-Francorchamps-style layout:
    long straights (energy deploy opportunities) interleaved with a mix of
    high- and low-speed corners (harvest opportunities). Not real circuit
    telemetry — see README for why, and the roadmap for calibrating against
    real data once available.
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


def total_length_m(track: list[Segment]) -> float:
    return sum(s.length_m for s in track)
