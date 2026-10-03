"""
A simple, non-optimised reference policy: deploy at a fixed moderate
fraction on every straight, harvest under braking into every corner.

Extracted from the (now archived, see archive/optimizer_strategy_layer/)
DP optimizer so the real-lap-time calibration test can stay in the core
test suite without depending on the DP solver, which is a different
problem class from the correlation model this repo is being aligned to
(see docs/plan_reconciliation.md).
"""

from src.config import VEHICLE
from src.energy.physics import AeroMode
from src.simulator.lap_sim import SegmentAction
from src.track.segments import Segment, SegmentType

BASELINE_DEPLOY_FRACTION = 0.35  # feasible given battery_capacity_mj < per-lap deploy cap


def baseline_policy(track: list[Segment]) -> list[SegmentAction]:
    policy = []
    for seg in track:
        if seg.seg_type == SegmentType.STRAIGHT:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.X_MODE,
                                         deploy_kw=BASELINE_DEPLOY_FRACTION * VEHICLE.mgu_k_power_kw))
        else:
            policy.append(SegmentAction(requested_aero_mode=AeroMode.Z_MODE,
                                         is_harvesting=seg.braking_zone))
    return policy
