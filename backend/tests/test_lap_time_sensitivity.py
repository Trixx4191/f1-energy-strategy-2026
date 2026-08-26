from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.lap_time_sensitivity import compare_laps


def test_identical_laps_have_zero_delta():
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    lap = session.laps[0]
    report = compare_laps(lap, lap)

    assert abs(report.total_delta_s) < 1e-6
    for s in report.segments:
        assert abs(s.delta_time_s) < 0.01


def test_segments_reconcile_to_total_delta():
    # two genuinely different laps (grip decay -> lap 2 is slower everywhere)
    session = SyntheticAdapter().load(n_corners=3, n_laps=2, grip_decay_per_lap=0.05, seed=1)
    lap_a, lap_b = session.laps[0], session.laps[1]
    report = compare_laps(lap_a, lap_b)

    # segment deltas should sum back to the actual lap time difference
    # (small numerical interpolation error tolerated)
    assert abs(report.reconciliation_error_s) < 0.05


def test_grip_loss_shows_up_as_positive_time_loss_in_corners():
    session = SyntheticAdapter().load(n_corners=3, n_laps=2, grip_decay_per_lap=0.05, seed=1)
    lap_a, lap_b = session.laps[0], session.laps[1]
    report = compare_laps(lap_a, lap_b)

    corner_segments = [s for s in report.segments if s.segment_label.startswith("Corner")]
    assert len(corner_segments) == 3
    # lap_b has less grip everywhere -> should be losing time (not gaining) in corners
    assert all(s.delta_time_s >= -0.01 for s in corner_segments)
    assert sum(s.delta_time_s for s in corner_segments) > 0


def test_localized_speed_penalty_shows_up_as_time_loss_concentrated_in_that_corner():
    # corner 2 gets a direct 15% speed reduction -> real, attributable time loss
    session = SyntheticAdapter().load(
        n_corners=3, n_laps=1, speed_penalty={2: 0.85}, seed=1
    )
    # reference lap: no penalty, same seed/track
    ref_session = SyntheticAdapter().load(n_corners=3, n_laps=1, seed=1)

    report = compare_laps(ref_session.laps[0], session.laps[0])
    corner_segments = {s.segment_label: s for s in report.segments if s.segment_label.startswith("Corner")}

    # corner 2 should show the largest time loss of the three
    losses = {label: s.delta_time_s for label, s in corner_segments.items()}
    worst = max(losses, key=losses.get)
    assert worst == "Corner 2"
    assert corner_segments["Corner 2"].delta_time_s > 0
    assert any("apex speed" in f for f in corner_segments["Corner 2"].associated_factors)
