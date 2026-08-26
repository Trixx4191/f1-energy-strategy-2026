from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.driver_performance import (
    compute_consistency_report,
    compute_lap_driver_report,
)
from backend.pipeline.segmentation import segment_corners


def test_braking_point_detected_per_corner():
    session = SyntheticAdapter().load(n_corners=3)
    lap = session.laps[0]
    corners = segment_corners(lap)
    metrics = compute_lap_driver_report(lap, corners)

    assert len(metrics) == 3
    for m in metrics:
        assert m.braking_point_distance is not None
        assert m.peak_deceleration_g is not None
        assert m.peak_deceleration_g < 0  # deceleration, so negative long_g-equivalent


def test_steering_metrics_present_when_channel_available():
    session = SyntheticAdapter().load(n_corners=2)
    lap = session.laps[0]
    corners = segment_corners(lap)
    metrics = compute_lap_driver_report(lap, corners)

    for m in metrics:
        assert m.steering_smoothness is not None
        assert 0 < m.steering_smoothness <= 1.0
        assert m.steering_peak_velocity_deg_s is not None
        assert m.steering_peak_velocity_deg_s > 0


def test_confidence_drops_without_steering_channel():
    session = SyntheticAdapter().load(n_corners=2)
    lap = session.laps[0]
    # simulate a source that doesn't provide steering_angle
    lap.data_quality.available_channels = [
        c for c in lap.data_quality.available_channels if c != "steering_angle"
    ]
    corners = segment_corners(lap)
    metrics = compute_lap_driver_report(lap, corners)

    for m in metrics:
        assert m.steering_smoothness is None
        assert m.confidence < 1.0


def test_consistency_report_reflects_injected_noise():
    # noisy driver: braking point jitter across laps
    session = SyntheticAdapter().load(n_corners=2, n_laps=8, noise_std=0.05, seed=1)
    per_lap_metrics = []
    for lap in session.laps:
        corners = segment_corners(lap)
        per_lap_metrics.append(compute_lap_driver_report(lap, corners))

    consistency = compute_consistency_report(per_lap_metrics)

    assert len(consistency) == 2
    for c in consistency:
        assert c.n_laps == 8
        # with noise injected, braking point std should be meaningfully > 0
        assert c.braking_point_std_m is not None
        assert c.braking_point_std_m > 0.5


def test_consistency_is_near_zero_without_noise():
    session = SyntheticAdapter().load(n_corners=2, n_laps=5, noise_std=0.0, seed=1)
    per_lap_metrics = []
    for lap in session.laps:
        corners = segment_corners(lap)
        per_lap_metrics.append(compute_lap_driver_report(lap, corners))

    consistency = compute_consistency_report(per_lap_metrics)
    for c in consistency:
        # zero injected noise -> laps should be near-identical
        assert c.braking_point_std_m < 0.5
