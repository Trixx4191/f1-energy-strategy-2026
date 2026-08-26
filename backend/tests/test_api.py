"""
API integration tests.

Every endpoint verified live via manual curl during development — this
file is what turns that into an automated regression test, using
FastAPI's TestClient (no real server process needed). Before this file
existed, backend/api/main.py had 0% automated test coverage despite
being the most-exercised code in the whole build; that gap is exactly
what this file closes.

Uses a fresh session per test class where order matters (the in-memory
_sessions store is module-level and persists across requests, same as
it would in a real running server).
"""

from fastapi.testclient import TestClient

from backend.api.main import app

client = TestClient(app)


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_create_synthetic_session_and_get_corners():
    resp = client.post("/sessions/synthetic?n_corners=3&n_laps=2")
    assert resp.status_code == 200
    body = resp.json()
    assert body["n_laps"] == 2
    session_id = body["session_id"]

    resp = client.get(f"/sessions/{session_id}/laps/1/corners")
    assert resp.status_code == 200
    assert len(resp.json()["corners"]) == 3


def test_get_trace():
    client.post("/sessions/synthetic?n_corners=2&n_laps=1")
    resp = client.get("/sessions/synthetic-latest/laps/1/trace")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["speed"]) > 0
    assert len(body["speed"]) == len(body["throttle"])


def test_driver_report_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=1")
    resp = client.get("/sessions/synthetic-latest/laps/1/driver-report")
    assert resp.status_code == 200
    corners = resp.json()["corners"]
    assert len(corners) == 2
    assert corners[0]["braking_point_distance"] is not None


def test_balance_report_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=1")
    resp = client.get("/sessions/synthetic-latest/balance-report?lap_number=1")
    assert resp.status_code == 200
    assert len(resp.json()["corners"]) == 2


def test_consistency_report_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=4&noise_std=0.03")
    resp = client.get("/sessions/synthetic-latest/consistency-report")
    assert resp.status_code == 200
    assert len(resp.json()["corners"]) == 2


def test_physics_check_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=1")
    resp = client.get("/sessions/synthetic-latest/laps/1/physics-check")
    assert resp.status_code == 200
    # clean synthetic data -> no flags
    assert resp.json()["n_flags"] == 0


def test_powertrain_report_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=1")
    resp = client.get("/sessions/synthetic-latest/laps/1/powertrain-report")
    assert resp.status_code == 200
    assert resp.json()["confidence"] > 0.5


def test_tyre_stint_report_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=8&grip_decay_per_lap=0.03")
    resp = client.get("/sessions/synthetic-latest/tyre-stint-report")
    assert resp.status_code == 200
    assert resp.json()["is_significant"] is True


def test_brake_stint_report_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=6&brake_fade_from_lap=4")
    resp = client.get("/sessions/synthetic-latest/brake-stint-report")
    assert resp.status_code == 200
    assert any(f["fade_detected"] for f in resp.json()["fade_by_corner"])


def test_compare_laps_endpoint():
    client.post("/sessions/synthetic?n_corners=2&n_laps=4&grip_decay_per_lap=0.03")
    resp = client.get("/sessions/synthetic-latest/compare-laps?lap_a=1&lap_b=4")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_delta_s"] is not None
    assert len(body["segments"]) > 0


def test_recommendations_endpoint():
    client.post("/sessions/synthetic?n_corners=3&n_laps=8&grip_decay_per_lap=0.03&brake_fade_from_lap=4")
    resp = client.get("/sessions/synthetic-latest/recommendations")
    assert resp.status_code == 200
    categories = {r["category"] for r in resp.json()["recommendations"]}
    assert "tyre_strategy" in categories


def test_session_not_found_returns_404():
    resp = client.get("/sessions/does-not-exist/laps/1/corners")
    assert resp.status_code == 404


def test_lap_not_found_returns_404():
    client.post("/sessions/synthetic?n_corners=2&n_laps=1")
    resp = client.get("/sessions/synthetic-latest/laps/999/corners")
    assert resp.status_code == 404


def test_ask_without_api_key_returns_clean_503_not_a_crash():
    import os

    client.post("/sessions/synthetic?n_corners=2&n_laps=1")
    had_key = os.environ.pop("ANTHROPIC_API_KEY", None)
    try:
        resp = client.post("/sessions/synthetic-latest/ask?question=test")
        assert resp.status_code == 503
        assert "ANTHROPIC_API_KEY" in resp.json()["detail"]
    finally:
        if had_key is not None:
            os.environ["ANTHROPIC_API_KEY"] = had_key


def test_csv_preview_and_upload_endpoints(tmp_path):
    import csv as csv_module

    from backend.adapters.sim_racing_adapter import SIM_RACING_DEFAULT_MAPPING
    from backend.adapters.synthetic import SyntheticAdapter

    session = SyntheticAdapter().load(n_corners=2, n_laps=1, seed=1)
    csv_path = tmp_path / "upload.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv_module.DictWriter(f, fieldnames=list(SIM_RACING_DEFAULT_MAPPING.values()) + ["Lap"])
        writer.writeheader()
        for frame in session.laps[0].frames:
            row = {header: getattr(frame, field) for field, header in SIM_RACING_DEFAULT_MAPPING.items()}
            row["Lap"] = 1
            writer.writerow(row)

    with open(csv_path, "rb") as f:
        resp = client.post("/sessions/csv/preview-columns", files={"file": ("upload.csv", f, "text/csv")})
    assert resp.status_code == 200
    assert "Speed" in resp.json()["columns"]

    with open(csv_path, "rb") as f:
        resp = client.post(
            "/sessions/csv",
            files={"file": ("upload.csv", f, "text/csv")},
            data={"source_type": "sim_racing"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["n_laps"] == 1
    assert "speed" in body["data_quality_per_lap"]["1"]["available_channels"]
