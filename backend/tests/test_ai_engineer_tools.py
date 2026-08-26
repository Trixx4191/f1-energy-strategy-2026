from backend.adapters.synthetic import SyntheticAdapter
from backend.ai_engineer.tools import dispatch_tool


def _session(**kwargs):
    return SyntheticAdapter().load(**kwargs)


def test_get_session_summary():
    session = _session(n_corners=3, n_laps=4, seed=1)
    result = dispatch_tool("get_session_summary", {}, session)
    assert result["n_laps"] == 4
    assert result["lap_numbers"] == [1, 2, 3, 4]
    assert "error" not in result


def test_get_corner_metrics():
    session = _session(n_corners=3, seed=1)
    result = dispatch_tool("get_corner_metrics", {"lap_number": 1}, session)
    assert "error" not in result
    assert len(result["corners"]) == 3
    assert result["corners"][0]["braking_point_distance"] is not None


def test_get_balance_report():
    session = _session(n_corners=2, seed=1, balance_bias={1: {"entry": 0.5}})
    result = dispatch_tool("get_balance_report", {"lap_number": 1}, session)
    assert "error" not in result
    corner1 = next(c for c in result["corners"] if c["corner_index"] == 1)
    assert corner1["entry"]["label"] == "understeer"


def test_get_tyre_report():
    session = _session(n_corners=2, n_laps=8, grip_decay_per_lap=0.03, seed=1)
    result = dispatch_tool("get_tyre_report", {}, session)
    assert "error" not in result
    assert result["is_significant"] is True


def test_get_brake_report():
    session = _session(n_corners=2, n_laps=6, brake_fade_from_lap=4, seed=1)
    result = dispatch_tool("get_brake_report", {}, session)
    assert "error" not in result
    assert any(f["fade_detected"] for f in result["fade_by_corner"])


def test_get_powertrain_report():
    session = _session(n_corners=2, seed=1)
    result = dispatch_tool("get_powertrain_report", {"lap_number": 1}, session)
    assert "error" not in result
    assert result["n_shifts"] > 0


def test_compare_laps_tool():
    session = _session(n_corners=2, n_laps=2, speed_penalty={1: 0.85}, seed=1)
    result = dispatch_tool("compare_laps", {"lap_a": 1, "lap_b": 2}, session)
    # note: speed_penalty applies identically to every lap in this synthetic
    # model (it's not lap-specific), so this mainly proves the tool wiring
    # works end-to-end and returns well-formed segments
    assert "error" not in result
    assert len(result["segments"]) > 0


def test_get_recommendations_tool():
    session = _session(n_corners=3, n_laps=6, grip_decay_per_lap=0.03, seed=1)
    result = dispatch_tool("get_recommendations", {}, session)
    assert "error" not in result
    assert any(r["category"] == "tyre_strategy" for r in result["recommendations"])


def test_unknown_lap_returns_error_not_exception():
    session = _session(n_corners=2, seed=1)
    result = dispatch_tool("get_corner_metrics", {"lap_number": 999}, session)
    assert "error" in result


def test_unknown_tool_returns_error_not_exception():
    session = _session(n_corners=2, seed=1)
    result = dispatch_tool("not_a_real_tool", {}, session)
    assert "error" in result
