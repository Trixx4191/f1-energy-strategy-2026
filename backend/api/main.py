"""
Phase 0 API: load a session (synthetic for now, FastF1 once you have
network access) and return detected corners + the speed trace, ready
for the frontend to plot.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware

from backend.adapters.synthetic import SyntheticAdapter
from backend.adapters.generic_csv_adapter import GenericCSVAdapter, infer_column_mapping, list_csv_columns
from backend.adapters.sim_racing_adapter import SimRacingAdapter
from backend.ai_engineer.cache import InMemoryCache
from backend.ai_engineer.loop import run_ai_engineer_query
from backend.modules.brake import compute_brake_stint_report
from backend.modules.driver_performance import (
    compute_consistency_report,
    compute_lap_driver_report,
)
from backend.modules.lap_time_sensitivity import compare_laps
from backend.modules.powertrain import compute_lap_powertrain_report
from backend.modules.tyre import compute_tyre_stint_report
from backend.modules.vehicle_balance import compute_lap_balance_report
from backend.pipeline.physics_validation import validate_lap
from backend.pipeline.segmentation import segment_corners
from backend.recommendations.engine import generate_recommendations

app = FastAPI(title="Telemetry Analysis Engine", version="0.1.0-phase0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten before real deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

# in-memory session store for phase 0 — replace with DuckDB/Postgres in later phases
_sessions: dict[str, object] = {}
_ai_cache = InMemoryCache()  # module-level so it persists across requests within this process


@app.post("/sessions/{session_id}/ask")
def ask_ai_engineer(session_id: str, question: str):
    import os

    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise HTTPException(
            503,
            "ANTHROPIC_API_KEY is not set on this server — the AI Engineer's tool layer, "
            "caching, and loop control-flow are all tested (see backend/tests/test_ai_engineer_*.py), "
            "but a live model call needs a real key. Set ANTHROPIC_API_KEY and restart to enable this endpoint.",
        )

    from backend.ai_engineer.loop import AnthropicSDKClient

    client = AnthropicSDKClient()
    result = run_ai_engineer_query(session, question, client=client, cache=_ai_cache)
    return {
        "answer": result.answer,
        "cached": result.cached,
        "tool_calls_made": result.tool_calls_made,
        "hit_turn_limit": result.hit_turn_limit,
    }


@app.post("/sessions/csv/preview-columns")
async def preview_csv_columns(file: UploadFile = File(...)):
    """Backend for the column-mapping wizard: shows the user their CSV's
    headers plus TAE's best-guess auto-mapping, before they confirm/correct it."""
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    columns = list_csv_columns(tmp_path)
    suggested_mapping = infer_column_mapping(columns)
    return {"columns": columns, "suggested_mapping": suggested_mapping}


@app.post("/sessions/csv")
async def create_csv_session(
    file: UploadFile = File(...),
    source_type: str = Form("generic"),  # "generic" | "sim_racing"
    column_mapping_json: str | None = Form(None),
    lap_column: str | None = Form(None),
    driver: str | None = Form(None),
    track: str | None = Form(None),
):
    import json
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    column_mapping = json.loads(column_mapping_json) if column_mapping_json else None
    adapter = SimRacingAdapter() if source_type == "sim_racing" else GenericCSVAdapter()

    try:
        session = adapter.load(
            tmp_path, column_mapping=column_mapping, lap_column=lap_column, driver=driver, track=track,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"failed to load CSV: {e}")

    session_id = f"csv-{source_type}-latest"
    _sessions[session_id] = session
    return {
        "session_id": session_id,
        "n_laps": len(session.laps),
        "lap_numbers": [l.lap_number for l in session.laps],
        "data_quality_per_lap": {
            l.lap_number: {
                "available_channels": l.data_quality.available_channels,
                "missing_channels": l.data_quality.missing_channels,
                "notes": l.data_quality.notes,
            }
            for l in session.laps
        },
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/sessions/synthetic")
def create_synthetic_session(
    n_corners: int = 3,
    n_laps: int = 1,
    noise_std: float = 0.0,
    grip_decay_per_lap: float = 0.0,
    brake_fade_from_lap: int | None = None,
):
    session = SyntheticAdapter().load(
        n_corners=n_corners,
        n_laps=n_laps,
        noise_std=noise_std,
        grip_decay_per_lap=grip_decay_per_lap,
        brake_fade_from_lap=brake_fade_from_lap,
    )
    session_id = "synthetic-latest"
    _sessions[session_id] = session
    return {"session_id": session_id, "n_laps": len(session.laps)}


@app.get("/sessions/{session_id}/laps/{lap_number}/physics-check")
def get_physics_check(session_id: str, lap_number: int):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")
    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    flags = validate_lap(lap)
    return {"lap_number": lap_number, "n_flags": len(flags), "flags": [f.__dict__ for f in flags]}


@app.get("/sessions/{session_id}/laps/{lap_number}/powertrain-report")
def get_powertrain_report(session_id: str, lap_number: int):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")
    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    report = compute_lap_powertrain_report(lap)
    return {
        "lap_number": report.lap_number,
        "confidence": report.confidence,
        "shifts": [s.__dict__ for s in report.shifts],
        "early_upshifts": report.early_upshifts,
        "coast_segments": [c.__dict__ for c in report.coast_segments],
        "total_coast_distance_m": report.total_coast_distance_m,
        "gear_usage_distance_m": report.gear_usage_distance_m,
        "notes": report.notes,
    }


@app.get("/sessions/{session_id}/tyre-stint-report")
def get_tyre_stint_report(session_id: str):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    report = compute_tyre_stint_report(session.laps)
    return {
        "samples": [s.__dict__ for s in report.samples],
        "degradation_slope_per_lap": report.degradation_slope_per_lap,
        "degradation_pct_over_stint": report.degradation_pct_over_stint,
        "is_significant": report.is_significant,
        "confidence": report.confidence,
        "measured_temps_available": report.measured_temps_available,
        "notes": report.notes,
    }


@app.get("/sessions/{session_id}/brake-stint-report")
def get_brake_stint_report(session_id: str):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    report = compute_brake_stint_report(session.laps)
    return {
        "zone_energy_by_lap": {
            str(lap_num): [e.__dict__ for e in zones]
            for lap_num, zones in report.zone_energy_by_lap.items()
        },
        "fade_by_corner": [f.__dict__ for f in report.fade_by_corner],
        "confidence": report.confidence,
        "notes": report.notes,
    }


@app.get("/sessions/{session_id}/compare-laps")
def get_lap_comparison(session_id: str, lap_a: int, lap_b: int):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")
    la = next((l for l in session.laps if l.lap_number == lap_a), None)
    lb = next((l for l in session.laps if l.lap_number == lap_b), None)
    if la is None or lb is None:
        raise HTTPException(404, "one or both laps not found")

    report = compare_laps(la, lb)
    return {
        "lap_a_number": report.lap_a_number,
        "lap_b_number": report.lap_b_number,
        "lap_a_time": report.lap_a_time,
        "lap_b_time": report.lap_b_time,
        "total_delta_s": report.total_delta_s,
        "reconciliation_error_s": report.reconciliation_error_s,
        "segments": [s.__dict__ for s in report.segments],
    }


@app.get("/sessions/{session_id}/recommendations")
def get_recommendations(session_id: str):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    report = generate_recommendations(session.laps)
    return {
        "recommendations": [
            {
                "title": r.title,
                "category": r.category.value,
                "confidence": r.confidence,
                "evidence": r.evidence,
                "suggested_action": r.suggested_action,
            }
            for r in report.recommendations
        ],
        "notes": report.notes,
    }


@app.get("/sessions/{session_id}/laps/{lap_number}/driver-report")
def get_driver_report(session_id: str, lap_number: int):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")
    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    corners = segment_corners(lap)
    metrics = compute_lap_driver_report(lap, corners)
    return {"lap_number": lap_number, "corners": [m.__dict__ for m in metrics]}


@app.get("/sessions/{session_id}/balance-report")
def get_balance_report(session_id: str, lap_number: int = 1):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")
    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    corners = segment_corners(lap)
    balance = compute_lap_balance_report(lap, corners)
    return {
        "lap_number": lap_number,
        "corners": [
            {
                "corner_index": b.corner_index,
                "entry": b.entry.__dict__,
                "mid": b.mid.__dict__,
                "exit": b.exit.__dict__,
                "calibration_k": b.calibration_k,
                "confidence": b.confidence,
            }
            for b in balance
        ],
    }


@app.get("/sessions/{session_id}/consistency-report")
def get_consistency_report(session_id: str):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    per_lap_metrics = []
    for lap in session.laps:
        corners = segment_corners(lap)
        per_lap_metrics.append(compute_lap_driver_report(lap, corners))

    consistency = compute_consistency_report(per_lap_metrics)
    return {"corners": [c.__dict__ for c in consistency]}


@app.get("/sessions/{session_id}/laps/{lap_number}/corners")
def get_corners(session_id: str, lap_number: int):
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    corners = segment_corners(lap)
    return {
        "lap_number": lap_number,
        "lap_time": lap.lap_time,
        "data_quality": lap.data_quality.model_dump(),
        "corners": [
            {
                "corner_index": c.corner_index,
                "braking_start_idx": c.braking_start_idx,
                "turn_in_idx": c.turn_in_idx,
                "apex_idx": c.apex_idx,
                "exit_idx": c.exit_idx,
                "full_throttle_idx": c.full_throttle_idx,
                "min_speed_kmh": c.min_speed_kmh,
            }
            for c in corners
        ],
    }


@app.get("/sessions/{session_id}/laps/{lap_number}/trace")
def get_trace(session_id: str, lap_number: int):
    """Speed trace for plotting — this is what the frontend chart consumes."""
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found — POST /sessions/synthetic first")

    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise HTTPException(404, "lap not found")

    return {
        "t": [f.t for f in lap.frames],
        "distance": [f.distance for f in lap.frames],
        "speed": [f.speed for f in lap.frames],
        "throttle": [f.throttle for f in lap.frames],
        "brake": [f.brake for f in lap.frames],
        "steering_angle": [f.steering_angle for f in lap.frames],
    }
