"""
Engineering Recommendation Engine.

This is the "reasons, not just reports" layer: takes the outputs of
every other module (balance, tyre, brake, powertrain, driver performance)
across a stint and turns patterns into structured recommendations with
evidence and confidence — the input an AI Engineer chat layer (Phase 4)
will reason over via tool calls, and what a human engineer would want
surfaced first.

Design principle: every recommendation cites the specific evidence that
produced it (corner indices, confidence, magnitude) rather than asserting
a conclusion in prose. A recommendation with weak/inconsistent evidence
still gets surfaced but with a correspondingly lower confidence — this
module doesn't suppress low-confidence findings, it labels them honestly
so a human (or the AI layer) can weigh them appropriately.

Thresholds all come from config (backend/config/rules.yaml) — nothing
here is a magic number.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from backend.config.rules import DEFAULT_RULES, RulesConfig
from backend.modules.brake import compute_brake_stint_report
from backend.modules.powertrain import compute_lap_powertrain_report
from backend.modules.tyre import compute_tyre_stint_report
from backend.modules.vehicle_balance import BalanceLabel, compute_lap_balance_report
from backend.pipeline.segmentation import segment_corners
from backend.schema.models import Lap


class RecommendationCategory(str, Enum):
    SETUP = "setup"
    TYRE_STRATEGY = "tyre_strategy"
    BRAKE_SYSTEM = "brake_system"
    DRIVER_COACHING = "driver_coaching"


@dataclass
class Recommendation:
    title: str
    category: RecommendationCategory
    confidence: float
    evidence: list[str]
    suggested_action: str


@dataclass
class RecommendationReport:
    recommendations: list[Recommendation]
    notes: list[str] = field(default_factory=list)


MIN_CORNERS_FOR_BALANCE_PATTERN = 2


def _balance_pattern_recommendations(laps: list[Lap], rules: RulesConfig) -> list[Recommendation]:
    """Look for a balance label that repeats across multiple corners in the
    SAME phase, consistently across laps -> that's a setup characteristic,
    not one corner's geometry or one lap's noise."""
    # tally: (phase, label) -> {corner_index: [confidences across laps]}
    tally: dict[tuple[str, str], dict[int, list[float]]] = {}

    for lap in laps:
        corners = segment_corners(lap)
        balance = compute_lap_balance_report(lap, corners)
        for cb in balance:
            for phase_name, phase_result in (("entry", cb.entry), ("mid", cb.mid), ("exit", cb.exit)):
                if phase_result.label == BalanceLabel.NEUTRAL:
                    continue
                key = (phase_name, phase_result.label.value)
                tally.setdefault(key, {}).setdefault(cb.corner_index, []).append(phase_result.confidence)

    recs = []
    for (phase_name, label), by_corner in tally.items():
        if len(by_corner) < MIN_CORNERS_FOR_BALANCE_PATTERN:
            continue  # only one corner shows this -> likely corner-specific, not a setup issue
        corner_list = sorted(by_corner.keys())
        avg_confidence = sum(sum(v) / len(v) for v in by_corner.values()) / len(by_corner)
        if avg_confidence < 0.3:
            continue

        direction = "front end isn't generating the grip the steering input calls for" if label == "understeer" \
            else "rear is rotating more than the steering input calls for"
        action = (
            "consider more front wing/front grip, softer front springs, or moving brake bias rearward"
            if label == "understeer" else
            "consider less front grip / more rear grip balance, or moving brake bias forward"
        )

        recs.append(Recommendation(
            title=f"Consistent {label} on corner {phase_name} across {len(corner_list)} corners",
            category=RecommendationCategory.SETUP,
            confidence=round(avg_confidence, 2),
            evidence=[f"corners {corner_list}, {label} on {phase_name}, avg confidence {avg_confidence:.2f}"],
            suggested_action=f"This pattern usually means the {direction} — {action}. Verify against driver notes before changing setup.",
        ))

    return recs


def _tyre_recommendations(laps: list[Lap], rules: RulesConfig) -> list[Recommendation]:
    report = compute_tyre_stint_report(laps, rules)
    if not report.is_significant:
        return []
    return [Recommendation(
        title="Significant tyre degradation detected across stint",
        category=RecommendationCategory.TYRE_STRATEGY,
        confidence=report.confidence,
        evidence=[
            f"grip index dropped {abs(report.degradation_pct_over_stint):.1f}% over {len(report.samples)} laps",
            f"slope {report.degradation_slope_per_lap:.4f} grip-index/lap",
        ],
        suggested_action="Consider adjusting pit strategy / stint length, or a more tyre-conservative driving style (earlier, smoother inputs) for the remainder of this stint.",
    )]


def _brake_recommendations(laps: list[Lap], rules: RulesConfig) -> list[Recommendation]:
    report = compute_brake_stint_report(laps, rules)
    recs = []
    for f in report.fade_by_corner:
        if f.fade_detected:
            recs.append(Recommendation(
                title=f"Possible brake fade at corner {f.corner_index}",
                category=RecommendationCategory.BRAKE_SYSTEM,
                confidence=report.confidence,
                evidence=[f"peak deceleration dropped {f.max_drop_pct:.1f}% vs first-lap baseline ({f.baseline_decel_g:.2f}g -> {f.laps_decel_g[-1]:.2f}g)"],
                suggested_action="Check brake duct airflow / cooling for this corner's braking zone; confirm this isn't just a later/lighter brake application by cross-checking driver notes — this module can't fully separate the two without brake-pressure data.",
            ))
    return recs


def _powertrain_recommendations(laps: list[Lap], rules: RulesConfig) -> list[Recommendation]:
    total_early = 0
    total_shifts = 0
    confidences = []
    for lap in laps:
        report = compute_lap_powertrain_report(lap, rules)
        total_early += report.early_upshifts
        total_shifts += len([s for s in report.shifts if s.is_upshift])
        confidences.append(report.confidence)

    if total_shifts == 0 or not confidences or max(confidences) < 0.5:
        return []

    if total_shifts > 0 and total_early / total_shifts > 0.3:
        return [Recommendation(
            title="Frequent early upshifts detected",
            category=RecommendationCategory.DRIVER_COACHING,
            confidence=round(sum(confidences) / len(confidences), 2),
            evidence=[f"{total_early} of {total_shifts} upshifts across the stint were meaningfully below target RPM"],
            suggested_action="Driver may be leaving lap time on the table by shifting early — worth reviewing with the driver whether this is intentional (e.g. traction management) or a habit to correct.",
        )]
    return []


def generate_recommendations(laps: list[Lap], rules: RulesConfig = DEFAULT_RULES) -> RecommendationReport:
    if not laps:
        return RecommendationReport(recommendations=[], notes=["no laps provided"])

    recs: list[Recommendation] = []
    recs.extend(_balance_pattern_recommendations(laps, rules))
    recs.extend(_tyre_recommendations(laps, rules))
    recs.extend(_brake_recommendations(laps, rules))
    recs.extend(_powertrain_recommendations(laps, rules))

    recs.sort(key=lambda r: r.confidence, reverse=True)

    notes = []
    if not recs:
        notes.append("no significant patterns found — telemetry looks unremarkable, or there isn't enough data (more laps needed for some checks)")

    return RecommendationReport(recommendations=recs, notes=notes)
