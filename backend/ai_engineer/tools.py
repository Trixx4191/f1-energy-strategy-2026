"""
AI Engineer tools.

These are the ONLY way the model can look at session data — it never
sees raw telemetry. Every tool wraps an already-computed, already-tested
module from backend/modules or backend/recommendations. This is the
difference between "an LLM wrapper hallucinating over CSV rows" and "an
AI Engineer reasoning over verified engineering data": the model can only
ever cite numbers this layer actually computed and tested.

TOOL_SCHEMAS is in Anthropic's tool-use format and can be passed directly
as the `tools` parameter of a messages.create() call. dispatch_tool()
routes a tool_use block's name+input to the right module call and returns
a JSON-serializable result.
"""

from __future__ import annotations

from backend.modules.brake import compute_brake_stint_report
from backend.modules.driver_performance import compute_lap_driver_report
from backend.modules.lap_time_sensitivity import compare_laps as _compare_laps
from backend.modules.powertrain import compute_lap_powertrain_report
from backend.modules.tyre import compute_tyre_stint_report
from backend.modules.vehicle_balance import compute_lap_balance_report
from backend.pipeline.segmentation import segment_corners
from backend.recommendations.engine import generate_recommendations
from backend.schema.models import Session

TOOL_SCHEMAS = [
    {
        "name": "get_session_summary",
        "description": "Get basic info about the loaded session: track, driver, session type, and how many laps are available.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_corner_metrics",
        "description": "Get per-corner driver performance metrics (braking point, peak deceleration, steering smoothness, throttle pickup, apex speed) for a specific lap. Every value has a confidence score based on data availability.",
        "input_schema": {
            "type": "object",
            "properties": {"lap_number": {"type": "integer", "description": "1-indexed lap number"}},
            "required": ["lap_number"],
        },
    },
    {
        "name": "get_balance_report",
        "description": "Get vehicle balance classification (neutral/understeer/oversteer) for entry/mid/exit of every corner in a specific lap, with confidence scores.",
        "input_schema": {
            "type": "object",
            "properties": {"lap_number": {"type": "integer"}},
            "required": ["lap_number"],
        },
    },
    {
        "name": "get_tyre_report",
        "description": "Get the tyre degradation trend across the whole loaded stint (all laps) — estimated grip index per lap, slope, and whether the drop is statistically meaningful.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_brake_report",
        "description": "Get brake energy per braking zone and fade detection across the whole loaded stint (all laps).",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_powertrain_report",
        "description": "Get gear/shift analysis, coast segments, and early-upshift detection for a specific lap.",
        "input_schema": {
            "type": "object",
            "properties": {"lap_number": {"type": "integer"}},
            "required": ["lap_number"],
        },
    },
    {
        "name": "compare_laps",
        "description": "Compare two laps and attribute the total lap-time delta to specific corners/straights, with likely contributing factors (braking point, apex speed, throttle pickup differences) for each segment.",
        "input_schema": {
            "type": "object",
            "properties": {
                "lap_a": {"type": "integer", "description": "reference lap number"},
                "lap_b": {"type": "integer", "description": "lap number being explained"},
            },
            "required": ["lap_a", "lap_b"],
        },
    },
    {
        "name": "get_recommendations",
        "description": "Get engineering recommendations synthesized across the whole stint (setup, tyre strategy, brake system, driver coaching), each with cited evidence and a confidence score. Requires patterns across multiple corners/laps, not one-off noise.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]


class ToolError(Exception):
    pass


def _get_lap(session: Session, lap_number: int):
    lap = next((l for l in session.laps if l.lap_number == lap_number), None)
    if lap is None:
        raise ToolError(f"lap {lap_number} not found in session (available: {[l.lap_number for l in session.laps]})")
    return lap


def dispatch_tool(tool_name: str, tool_input: dict, session: Session) -> dict:
    try:
        if tool_name == "get_session_summary":
            return {
                "track": session.metadata.track,
                "driver": session.metadata.driver,
                "session_type": session.metadata.session_type,
                "source": session.metadata.source.value,
                "n_laps": len(session.laps),
                "lap_numbers": [l.lap_number for l in session.laps],
            }

        if tool_name == "get_corner_metrics":
            lap = _get_lap(session, tool_input["lap_number"])
            corners = segment_corners(lap)
            metrics = compute_lap_driver_report(lap, corners)
            return {"lap_number": lap.lap_number, "corners": [m.__dict__ for m in metrics]}

        if tool_name == "get_balance_report":
            lap = _get_lap(session, tool_input["lap_number"])
            corners = segment_corners(lap)
            balance = compute_lap_balance_report(lap, corners)
            return {
                "lap_number": lap.lap_number,
                "corners": [
                    {
                        "corner_index": b.corner_index,
                        "entry": b.entry.__dict__,
                        "mid": b.mid.__dict__,
                        "exit": b.exit.__dict__,
                        "confidence": b.confidence,
                    }
                    for b in balance
                ],
            }

        if tool_name == "get_tyre_report":
            report = compute_tyre_stint_report(session.laps)
            return {
                "samples": [s.__dict__ for s in report.samples],
                "degradation_slope_per_lap": report.degradation_slope_per_lap,
                "degradation_pct_over_stint": report.degradation_pct_over_stint,
                "is_significant": report.is_significant,
                "confidence": report.confidence,
                "notes": report.notes,
            }

        if tool_name == "get_brake_report":
            report = compute_brake_stint_report(session.laps)
            return {
                "fade_by_corner": [f.__dict__ for f in report.fade_by_corner],
                "confidence": report.confidence,
                "notes": report.notes,
            }

        if tool_name == "get_powertrain_report":
            lap = _get_lap(session, tool_input["lap_number"])
            report = compute_lap_powertrain_report(lap)
            return {
                "lap_number": report.lap_number,
                "confidence": report.confidence,
                "n_shifts": len(report.shifts),
                "early_upshifts": report.early_upshifts,
                "total_coast_distance_m": report.total_coast_distance_m,
                "gear_usage_distance_m": report.gear_usage_distance_m,
                "notes": report.notes,
            }

        if tool_name == "compare_laps":
            lap_a = _get_lap(session, tool_input["lap_a"])
            lap_b = _get_lap(session, tool_input["lap_b"])
            report = _compare_laps(lap_a, lap_b)
            return {
                "lap_a_time": report.lap_a_time,
                "lap_b_time": report.lap_b_time,
                "total_delta_s": report.total_delta_s,
                "segments": [s.__dict__ for s in report.segments],
            }

        if tool_name == "get_recommendations":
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

        raise ToolError(f"unknown tool: {tool_name}")

    except ToolError as e:
        return {"error": str(e)}
    except Exception as e:  # noqa: BLE001 - deliberately broad, tool errors go back to the model, not a 500
        return {"error": f"tool execution failed: {e}"}
