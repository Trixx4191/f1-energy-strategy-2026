"""
Tests corner segmentation against synthetic telemetry with KNOWN ground
truth (exact apex frame indices are embedded by the generator). This is
the pattern to extend for every other detector: generate a case where
you know the answer, assert the detector finds it within tolerance.
"""

from backend.adapters.synthetic import SyntheticAdapter
from backend.pipeline.segmentation import segment_corners


def _ground_truth_apex_indices(lap) -> list[int]:
    for note in lap.data_quality.notes:
        if note.startswith("apex_frame_indices="):
            raw = note.split("=", 1)[1]
            return [int(x) for x in raw.split(",") if x]
    return []


def test_detects_correct_number_of_corners():
    session = SyntheticAdapter().load(n_corners=3)
    lap = session.laps[0]
    corners = segment_corners(lap)
    assert len(corners) == 3


def test_apex_detection_within_tolerance():
    session = SyntheticAdapter().load(n_corners=3)
    lap = session.laps[0]
    corners = segment_corners(lap)
    ground_truth = _ground_truth_apex_indices(lap)

    assert len(ground_truth) == len(corners)
    for detected, truth in zip(corners, ground_truth):
        # apex should be found within 3 frames (0.15s at 20Hz) of true minimum-speed point
        assert abs(detected.apex_idx - truth) <= 3, (
            f"apex off by {abs(detected.apex_idx - truth)} frames"
        )


def test_braking_zone_precedes_apex():
    session = SyntheticAdapter().load(n_corners=3)
    lap = session.laps[0]
    corners = segment_corners(lap)
    for c in corners:
        if c.braking_start_idx is not None:
            assert c.braking_start_idx < c.apex_idx


def test_exit_speed_recovers_after_apex():
    session = SyntheticAdapter().load(n_corners=3)
    lap = session.laps[0]
    corners = segment_corners(lap)
    speeds = [f.speed for f in lap.frames]
    for c in corners:
        assert speeds[c.exit_idx] >= speeds[c.apex_idx]


def test_handles_zero_corners_gracefully():
    session = SyntheticAdapter().load(n_corners=0)
    lap = session.laps[0]
    corners = segment_corners(lap)
    assert corners == []


def test_data_quality_completeness_score():
    session = SyntheticAdapter().load(n_corners=1)
    lap = session.laps[0]
    # synthetic adapter provides speed/throttle/brake/steering/gps/lat_g/long_g
    assert lap.data_quality.completeness_score > 0.8
