"""
Performance benchmark: how long does a full stint take to process
end-to-end through every analysis module?

Run: python3 -m backend.benchmarks.benchmark_stint

This is deliberately NOT a pytest test (perf numbers vary by machine and
shouldn't fail CI) — it's a standalone script producing a number worth
publishing in the README, per the original project plan's "polish"
phase. Run it on your own machine before quoting the number anywhere
official; the figure below is from THIS sandbox's CPU, not a guarantee
of what you'll see.
"""

from __future__ import annotations

import time

from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.brake import compute_brake_stint_report
from backend.modules.driver_performance import compute_consistency_report, compute_lap_driver_report
from backend.modules.powertrain import compute_lap_powertrain_report
from backend.modules.tyre import compute_tyre_stint_report
from backend.modules.vehicle_balance import compute_lap_balance_report
from backend.pipeline.physics_validation import validate_lap
from backend.pipeline.segmentation import segment_corners
from backend.recommendations.engine import generate_recommendations


def run_full_pipeline(n_corners: int, n_laps: int) -> dict:
    timings = {}

    t0 = time.perf_counter()
    session = SyntheticAdapter().load(
        n_corners=n_corners, n_laps=n_laps, grip_decay_per_lap=0.02, brake_fade_from_lap=n_laps // 2, seed=1,
    )
    timings["data_generation"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    per_lap_metrics = []
    for lap in session.laps:
        corners = segment_corners(lap)
        per_lap_metrics.append(compute_lap_driver_report(lap, corners))
    timings["segmentation_and_driver_report"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    compute_consistency_report(per_lap_metrics)
    timings["consistency_report"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    for lap in session.laps:
        corners = segment_corners(lap)
        compute_lap_balance_report(lap, corners)
    timings["balance_all_laps"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    compute_tyre_stint_report(session.laps)
    timings["tyre_stint_report"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    compute_brake_stint_report(session.laps)
    timings["brake_stint_report"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    for lap in session.laps:
        compute_lap_powertrain_report(lap)
    timings["powertrain_all_laps"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    for lap in session.laps:
        validate_lap(lap)
    timings["physics_validation_all_laps"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    generate_recommendations(session.laps)
    timings["recommendations"] = time.perf_counter() - t0

    timings["TOTAL"] = sum(timings.values())
    timings["n_laps"] = n_laps
    timings["n_corners"] = n_corners
    timings["n_frames_total"] = sum(len(lap.frames) for lap in session.laps)
    return timings


if __name__ == "__main__":
    print("Telemetry Analysis Engine — full-stint performance benchmark")
    print("=" * 60)

    # warmup pass: first call into scipy/numpy code paths has one-time
    # import/cache overhead that isn't representative of steady-state
    # performance. Discard this result, only report subsequent runs.
    print("\n(warmup pass, discarded)")
    run_full_pipeline(n_corners=10, n_laps=5)

    for n_corners, n_laps in [(15, 20), (18, 30)]:
        result = run_full_pipeline(n_corners, n_laps)
        print(f"\n{n_laps}-lap stint, {n_corners} corners/lap, {result['n_frames_total']:,} telemetry frames total")
        print("-" * 60)
        for stage, val in result.items():
            if stage in ("n_laps", "n_corners", "n_frames_total"):
                continue
            marker = " <-- " if stage == "TOTAL" else ""
            print(f"  {stage:<32s} {val*1000:8.1f} ms{marker}")

        analysis_only = result["TOTAL"] - result["data_generation"]
        print(f"  {'(analysis only, excl. data gen)':<32s} {analysis_only*1000:8.1f} ms  <- real number, since")
        print("                                            data_generation is synthetic-test-data overhead,")
        print("                                            not present when loading real FastF1/CSV data")
