import csv as csv_module

from backend.adapters.generic_csv_adapter import GenericCSVAdapter, infer_column_mapping, list_csv_columns
from backend.adapters.synthetic import SyntheticAdapter
from backend.pipeline.segmentation import segment_corners


def _session_to_csv(session, path, headers: dict[str, str], include_lap_column=True):
    """Write a synthetic Session out to CSV using arbitrary header names,
    to test round-tripping through the generic adapter. `headers` maps
    canonical_field -> the CSV header name to use for it."""
    lap = session.laps[0]
    fieldnames = list(headers.values()) + (["Lap"] if include_lap_column else [])

    with open(path, "w", newline="") as f:
        writer = csv_module.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for frame in lap.frames:
            row = {}
            for canonical_field, header in headers.items():
                row[header] = getattr(frame, canonical_field)
            if include_lap_column:
                row["Lap"] = lap.lap_number
            writer.writerow(row)


def test_infer_column_mapping_common_names():
    headers = ["Time", "Speed", "Throttle", "Brake", "SteeringWheelAngle", "LatAccel"]
    mapping = infer_column_mapping(headers)
    assert mapping["t"] == "Time"
    assert mapping["speed"] == "Speed"
    assert mapping["throttle"] == "Throttle"
    assert mapping["steering_angle"] == "SteeringWheelAngle"
    assert mapping["lat_g"] == "LatAccel"


def test_list_csv_columns(tmp_path):
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    csv_path = tmp_path / "test.csv"
    headers = {"t": "Time", "speed": "Speed_kmh", "throttle": "Throttle_pct"}
    _session_to_csv(session, csv_path, headers)

    columns = list_csv_columns(str(csv_path))
    assert "Time" in columns
    assert "Speed_kmh" in columns


def test_round_trip_with_auto_inferred_mapping(tmp_path):
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    original_lap = session.laps[0]
    csv_path = tmp_path / "test.csv"

    # deliberately non-obvious-but-recognizable header names
    headers = {
        "t": "Time",
        "distance": "LapDist",
        "speed": "Speed",
        "throttle": "Throttle",
        "brake": "Brake",
        "steering_angle": "SteeringWheelAngle",
        "lat_g": "LatAccel",
        "long_g": "LonAccel",
    }
    _session_to_csv(session, csv_path, headers)

    loaded = GenericCSVAdapter().load(str(csv_path))  # no explicit mapping -> auto-infer
    assert len(loaded.laps) == 1
    loaded_lap = loaded.laps[0]
    assert len(loaded_lap.frames) == len(original_lap.frames)

    # corner segmentation on the round-tripped data should find the same
    # number of corners as the original synthetic ground truth
    corners = segment_corners(loaded_lap)
    assert len(corners) == 3


def test_round_trip_preserves_apex_positions_within_tolerance(tmp_path):
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    csv_path = tmp_path / "test.csv"
    headers = {
        "t": "Time", "distance": "LapDist", "speed": "Speed", "throttle": "Throttle",
        "brake": "Brake", "steering_angle": "SteeringWheelAngle", "lat_g": "LatAccel", "long_g": "LonAccel",
    }
    _session_to_csv(session, csv_path, headers)

    loaded = GenericCSVAdapter().load(str(csv_path))
    loaded_lap = loaded.laps[0]
    original_lap = session.laps[0]

    original_corners = segment_corners(original_lap)
    loaded_corners = segment_corners(loaded_lap)

    assert len(original_corners) == len(loaded_corners)
    for oc, lc in zip(original_corners, loaded_corners):
        assert abs(oc.apex_idx - lc.apex_idx) <= 1  # CSV round-trip should be exact-ish (float precision only)


def test_missing_channels_correctly_flagged(tmp_path):
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    csv_path = tmp_path / "test.csv"
    # only export a partial set of channels, like a bare-bones consumer sim export
    headers = {"t": "Time", "speed": "Speed", "throttle": "Throttle", "brake": "Brake"}
    _session_to_csv(session, csv_path, headers)

    loaded = GenericCSVAdapter().load(str(csv_path))
    lap = loaded.laps[0]
    assert "steering_angle" in lap.data_quality.missing_channels
    assert "lat_g" in lap.data_quality.missing_channels
    assert "speed" in lap.data_quality.available_channels


def test_no_time_column_synthesizes_time_and_flags_it(tmp_path):
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    csv_path = tmp_path / "test.csv"
    headers = {"speed": "Speed", "throttle": "Throttle", "brake": "Brake"}
    _session_to_csv(session, csv_path, headers)

    loaded = GenericCSVAdapter().load(str(csv_path), assumed_hz=20.0)
    lap = loaded.laps[0]
    assert lap.frames[1].t - lap.frames[0].t == 0.05  # 1/20 Hz
    assert any("synthesized" in n for n in lap.data_quality.notes)


def test_explicit_column_mapping_overrides_auto_inference(tmp_path):
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    csv_path = tmp_path / "test.csv"
    # use a genuinely ambiguous/unusual header that auto-inference would miss
    headers = {"t": "Time", "speed": "Col_A", "throttle": "Col_B", "brake": "Col_C"}
    _session_to_csv(session, csv_path, headers)

    explicit_mapping = {"t": "Time", "speed": "Col_A", "throttle": "Col_B", "brake": "Col_C"}
    loaded = GenericCSVAdapter().load(str(csv_path), column_mapping=explicit_mapping)
    lap = loaded.laps[0]
    assert "speed" in lap.data_quality.available_channels
    assert lap.frames[10].speed is not None
