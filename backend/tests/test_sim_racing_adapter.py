from backend.adapters.sim_racing_adapter import SIM_RACING_DEFAULT_MAPPING, SimRacingAdapter
from backend.adapters.synthetic import SyntheticAdapter
from backend.pipeline.segmentation import segment_corners
from backend.schema.models import DataSource
from backend.tests.test_generic_csv_adapter import _session_to_csv


def test_default_mapping_round_trip(tmp_path):
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    csv_path = tmp_path / "iracing_export.csv"

    # write using the documented sim-racing default header names exactly
    headers = {k: v for k, v in SIM_RACING_DEFAULT_MAPPING.items()}
    _session_to_csv(session, csv_path, headers)

    loaded = SimRacingAdapter().load(str(csv_path))
    assert loaded.metadata.source == DataSource.SIM_RACING
    assert len(loaded.laps) == 1

    corners = segment_corners(loaded.laps[0])
    assert len(corners) == 3

    lap = loaded.laps[0]
    # with the full default channel set present, this should be a
    # high-confidence load, not a degraded one
    assert lap.data_quality.completeness_score > 0.8


def test_lap_column_split_into_multiple_laps(tmp_path):
    session = SyntheticAdapter().load(n_corners=2, n_laps=3, seed=1)
    csv_path = tmp_path / "multi_lap.csv"

    # write ALL laps into one CSV with a Lap column, like a real multi-lap export
    import csv as csv_module
    headers = SIM_RACING_DEFAULT_MAPPING
    with open(csv_path, "w", newline="") as f:
        writer = csv_module.DictWriter(f, fieldnames=list(headers.values()) + ["Lap"])
        writer.writeheader()
        for lap in session.laps:
            for frame in lap.frames:
                row = {header: getattr(frame, field) for field, header in headers.items()}
                row["Lap"] = lap.lap_number
                writer.writerow(row)

    loaded = SimRacingAdapter().load(str(csv_path))
    assert len(loaded.laps) == 3
    assert sorted(l.lap_number for l in loaded.laps) == [1, 2, 3]


def test_nonstandard_headers_fall_back_to_auto_inference(tmp_path):
    # simulate an export that DOESN'T match the documented defaults --
    # this is the "your export doesn't match, here's the fallback" path
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    csv_path = tmp_path / "different_tool_export.csv"

    nonstandard_headers = {
        "t": "timestamp",
        "speed": "speed_kph",
        "throttle": "throttle_pct",
        "brake": "brake_pct",
        "steering_angle": "steer_angle_deg",
    }
    _session_to_csv(session, csv_path, nonstandard_headers)

    loaded = SimRacingAdapter().load(str(csv_path))
    lap = loaded.laps[0]
    # auto-inference should still pick these up even though they don't
    # match SIM_RACING_DEFAULT_MAPPING's exact strings
    assert "speed" in lap.data_quality.available_channels
    assert "throttle" in lap.data_quality.available_channels
    assert lap.frames[10].speed is not None
