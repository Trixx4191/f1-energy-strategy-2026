from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.tyre import compute_tyre_stint_report


def test_no_degradation_on_clean_stint():
    session = SyntheticAdapter().load(n_corners=2, n_laps=6, seed=1)
    report = compute_tyre_stint_report(session.laps)

    assert report.is_significant is False
    assert abs(report.degradation_slope_per_lap) < 0.01


def test_injected_grip_decay_is_detected():
    session = SyntheticAdapter().load(n_corners=2, n_laps=8, grip_decay_per_lap=0.03, seed=1)
    report = compute_tyre_stint_report(session.laps)

    assert report.is_significant is True
    assert report.degradation_slope_per_lap < 0
    assert report.degradation_pct_over_stint < -5.0  # meaningful drop over the stint
    assert report.confidence > 0.5


def test_insufficient_laps_returns_low_confidence_no_trend():
    session = SyntheticAdapter().load(n_corners=2, n_laps=2, seed=1)
    report = compute_tyre_stint_report(session.laps)

    assert report.degradation_slope_per_lap is None
    assert report.is_significant is False
    assert report.confidence < 0.5


def test_flags_when_measured_tyre_temps_available():
    session = SyntheticAdapter().load(n_corners=2, n_laps=4, seed=1)
    for lap in session.laps:
        lap.data_quality.available_channels.append("tyre_temp_fl")

    report = compute_tyre_stint_report(session.laps)
    assert report.measured_temps_available is True
