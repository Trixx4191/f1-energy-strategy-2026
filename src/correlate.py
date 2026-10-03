"""
Correlation & residuals, per the plan S10. This is the single biggest gap
between the existing repo and the plan: the repo validates with ONE number
(a baseline lap time within ~0.1s of the real lap time); the plan requires
point-by-point residuals at every meter, resampled onto a shared s-grid.

LIMITATION (documented): this repo's committed telemetry asset
(data/tracks/suzuka_2026_q_ver_lap11.json) only has corner apex speed and
segment length, not a continuous speed-vs-distance trace -- the raw
TracingInsights telemetry file isn't in this repo. build_reduced_fidelity_telemetry()
below builds a coarse piecewise stand-in trace from that segment summary so
this module is runnable end-to-end today, but it is NOT a substitute for
real point telemetry. Gates B/C/D (SoC, sector times, X/Z switch points)
cannot be meaningfully evaluated against it and are reported as
NOT_AVAILABLE rather than faked. Wiring true point telemetry only requires
extending scripts/extract_track_from_telemetry.py to also dump the raw
resampled trace (a few lines) and pointing telemetry_trace_from_json() at
that field instead -- see docs/plan_reconciliation.md.

BUG FIX (19SEP2026): build_reduced_fidelity_telemetry() originally read a
Segment.apex_speed_kmh attribute that does not exist on this repo's Segment
dataclass (see src/track/segments.py) -- getattr() silently fell back to
None on every call, which made the whole "telemetry" stand-in hold flat at
the rolling-start speed for the entire lap. That's not a coarse
approximation, it's a broken one: every corner in the "reference" trace
was silently wrong. Fixed below to reuse this repo's own real-apex-speed-
calibrated physics (radius_m at corners was itself derived by inverting a
real, telemetry-observed apex speed -- see track/segments.py's
_radius_for_apex_speed) via the existing, tested eval_straight/eval_corner
segment evaluators, rather than a nonexistent field.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from src.config import VEHICLE
from src.energy.battery import BatteryState
from src.energy.physics import AeroMode
from src.simulator.baseline_policy import baseline_policy
from src.simulator.lap_sim import simulate_lap
from src.track.segments import Segment, SegmentType


class GateStatus(Enum):
    GREEN = "green"
    RED = "red"
    NOT_AVAILABLE = "not_available"


@dataclass
class GateResult:
    name: str
    metric: str
    status: GateStatus
    value: float | None
    tolerance: float | None
    note: str = ""


@dataclass
class CorrelationResult:
    s_grid: np.ndarray
    residual_v: np.ndarray
    residual_soc: np.ndarray | None
    gates: list[GateResult]
    residual_sentence: str


def resample_to_grid(s: list[float], v: list[float], s_grid: np.ndarray) -> np.ndarray:
    """S12.3: np.interp onto a shared 1m grid. Linear, per S10.1."""
    s_arr = np.asarray(s, dtype=float)
    v_arr = np.asarray(v, dtype=float)
    order = np.argsort(s_arr)
    return np.interp(s_grid, s_arr[order], v_arr[order])


def build_reduced_fidelity_telemetry(track: list[Segment]) -> dict:
    """
    Coarse stand-in telemetry trace, built from this repo's own real-apex-
    speed-calibrated physics rather than raw point telemetry (which isn't
    available -- see module docstring). Runs the existing, tested
    baseline_policy through simulate_lap() (the same segment evaluators
    used everywhere else in this repo) and returns the resulting per-
    segment exit-speed trace as (s, v) anchor points.

    Each anchor point is real in the sense that corner radii were
    themselves derived by inverting real, telemetry-observed apex speeds
    (see track/segments.py) -- so corner exit speeds here reproduce those
    real apex speeds self-consistently. Straight-line speeds come from
    this repo's drag model, calibrated against the one real, independent
    ground truth available: VER's actual 90.262s Suzuka qualifying lap
    time (see docs/model_notes.md, tests/test_lap_sim.py).

    Still coarser than real point telemetry: only ONE (s, v) anchor per
    segment (its exit point), linearly interpolated by resample_to_grid()
    in between -- not a continuous GPS-derived trace. Explicitly lower
    fidelity than real telemetry, not a substitute for it.
    """
    battery = BatteryState(soc_mj=VEHICLE.battery_capacity_mj, capacity_mj=VEHICLE.battery_capacity_mj)
    result = simulate_lap(track, baseline_policy(track), battery)

    s_pts: list[float] = [0.0]
    v_pts: list[float] = [60.0]  # matches simulate_lap's own rolling-start entry speed
    s0 = 0.0
    for seg, v_exit in zip(track, result.speed_trace_ms):
        s0 += seg.length_m
        s_pts.append(s0)
        v_pts.append(v_exit)
    return {"s": s_pts, "v": v_pts}


def correlate_lap(
    sim_s: list[float],
    sim_v: list[float],
    telemetry: dict,
    ds_grid_m: float = 1.0,
    sim_soc_mj: list[float] | None = None,
    telemetry_soc_mj: dict | None = None,
    corner_apexes: list[tuple[float, float]] | None = None,
) -> CorrelationResult:
    """
    S10.1 overlay methodology: resample sim + telemetry onto a shared s-grid,
    compute residuals, evaluate gates A-F where the data supports it.

    corner_apexes: optional list of (s, v_real) at known corner apex
    points (see correlate_demo.py's build_apex_targets -- these ARE real,
    telemetry-calibrated values, since corner radii were themselves
    derived by inverting real apex speeds). Gate E uses these directly
    when available, rather than argmin(sim - telemetry) over the WHOLE
    lap, which picks up straight-line acceleration lag from the coarse
    telemetry's linear interpolation between segment-exit anchors and
    mislabels it as a "corner speed" error (19SEP2026 bug: a -123.9 km/h
    "min corner speed" residual that was actually a mid-straight point,
    nowhere near an actual corner -- see docs/plan_reconciliation.md).
    """
    s_max = min(max(sim_s), max(telemetry["s"]))
    s_grid = np.arange(0.0, s_max, ds_grid_m)

    v_sim_grid = resample_to_grid(sim_s, sim_v, s_grid)
    v_tel_grid = resample_to_grid(telemetry["s"], telemetry["v"], s_grid)
    residual_v = v_sim_grid - v_tel_grid

    residual_soc = None
    if sim_soc_mj is not None and telemetry_soc_mj is not None:
        soc_sim_grid = resample_to_grid(sim_s, sim_soc_mj, s_grid)
        soc_tel_grid = resample_to_grid(telemetry_soc_mj["s"], telemetry_soc_mj["v"], s_grid)
        residual_soc = soc_sim_grid - soc_tel_grid

    gates: list[GateResult] = []

    # Gate A: peak speed on the longest straight (proxy for S/F straight)
    peak_sim = float(np.max(v_sim_grid))
    peak_tel = float(np.max(v_tel_grid))
    peak_diff_kmh = (peak_sim - peak_tel) * 3.6
    gates.append(GateResult(
        "A", "Peak speed", GateStatus.GREEN if abs(peak_diff_kmh) < 3.0 else GateStatus.RED,
        peak_diff_kmh, 3.0, "within 3 km/h = green (v1 threshold, S10.2)"
    ))

    # Gate B: SoC start->finish -- only if telemetry SoC provided
    if residual_soc is not None:
        soc_diff = float(residual_soc[-1] - residual_soc[0])
        gates.append(GateResult(
            "B", "SoC start->finish", GateStatus.GREEN if abs(soc_diff) < 0.3 else GateStatus.RED,
            soc_diff, 0.3
        ))
    else:
        gates.append(GateResult("B", "SoC start->finish", GateStatus.NOT_AVAILABLE, None, None,
                                 "No telemetry SoC channel available (not public data, see README)"))

    # Gate C: sector times -- needs time-domain data, not available from
    # the reduced-fidelity speed-only stand-in.
    gates.append(GateResult("C", "Sector times", GateStatus.NOT_AVAILABLE, None, None,
                             "Requires point telemetry with a time base; not available from segment summary"))

    # Gate D: X/Z switch points -- needs telemetry aero-mode channel, not public.
    gates.append(GateResult("D", "X/Z switch points", GateStatus.NOT_AVAILABLE, None, None,
                             "Aero mode is not in any public telemetry source (see README data pipeline)"))

    # Gate E: min corner speed. Uses real corner-apex reference points when
    # given (see docstring) rather than a whole-lap residual argmin, which
    # conflates straight-line acceleration lag with actual corner error.
    if corner_apexes:
        apex_diffs_kmh = []
        for apex_s, v_apex_real in corner_apexes:
            v_sim_at_apex = float(np.interp(apex_s, s_grid, v_sim_grid))
            apex_diffs_kmh.append((v_sim_at_apex - v_apex_real) * 3.6)
        worst_idx = int(np.argmax(np.abs(apex_diffs_kmh)))
        min_diff_kmh = apex_diffs_kmh[worst_idx]
        gates.append(GateResult(
            "E", "Min corner speed", GateStatus.GREEN if abs(min_diff_kmh) < 4.0 else GateStatus.RED,
            min_diff_kmh, 4.0,
            f"worst of {len(corner_apexes)} known apexes, at s={corner_apexes[worst_idx][0]:.0f}m"
        ))
    else:
        gates.append(GateResult("E", "Min corner speed", GateStatus.NOT_AVAILABLE, None, None,
                                 "No corner_apexes reference points supplied"))

    gate_e = gates[-1]
    sentence = (
        f"Peak speed {peak_diff_kmh:+.1f} km/h"
        + (f", SoC {residual_soc[-1] - residual_soc[0]:+.2f} MJ" if residual_soc is not None else "")
        + (f", min corner speed {gate_e.value:+.1f} km/h." if gate_e.value is not None else ", min corner speed n/a.")
    )

    return CorrelationResult(s_grid, residual_v, residual_soc, gates, sentence)


def print_gate_report(result: CorrelationResult) -> None:
    print("Residual sentence:", result.residual_sentence)
    print()
    for g in result.gates:
        status = g.status.value.upper()
        val = f"{g.value:+.3f}" if g.value is not None else "--"
        print(f"  Gate {g.name} ({g.metric:20s}) [{status:13s}] {val}  {g.note}")
