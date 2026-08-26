from backend.adapters.synthetic import SyntheticAdapter
from backend.pipeline.physics_validation import confidence_penalty, validate_lap


def test_clean_synthetic_lap_has_no_flags():
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    lap = session.laps[0]
    flags = validate_lap(lap)
    assert flags == []


def test_catches_implausible_speed_spike():
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    # simulate a sensor glitch / unit bug: one frame reports 900 km/h
    lap.frames[50].speed = 900.0
    flags = validate_lap(lap)
    assert any(f.field == "speed" and f.frame_index == 50 for f in flags)


def test_catches_implausible_lat_g():
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    lap.frames[200].lat_g = 15.0  # no real car pulls 15g
    flags = validate_lap(lap)
    assert any(f.field == "lat_g" and f.frame_index == 200 for f in flags)


def test_confidence_penalty_only_applies_within_window():
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    lap.frames[100].speed = 900.0
    flags = validate_lap(lap)

    assert confidence_penalty(flags, 90, 110) > 0.0
    assert confidence_penalty(flags, 200, 250) == 0.0
