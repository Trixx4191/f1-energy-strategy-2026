from backend.adapters.synthetic import SyntheticAdapter
from backend.recommendations.engine import RecommendationCategory, generate_recommendations


def test_clean_stint_produces_no_recommendations():
    session = SyntheticAdapter().load(n_corners=3, n_laps=6, seed=1)
    report = generate_recommendations(session.laps)
    assert report.recommendations == []
    assert report.notes


def test_consistent_understeer_across_corners_triggers_setup_recommendation():
    # entry understeer on corners 1 AND 2, consistently -> should read as a
    # setup characteristic (not corner-specific), single recommendation
    session = SyntheticAdapter().load(
        n_corners=3, n_laps=3, seed=1,
        balance_bias={1: {"entry": 0.5}, 2: {"entry": 0.5}},
    )
    report = generate_recommendations(session.laps)

    setup_recs = [r for r in report.recommendations if r.category == RecommendationCategory.SETUP]
    assert len(setup_recs) >= 1
    assert "understeer" in setup_recs[0].title.lower()
    assert setup_recs[0].confidence > 0


def test_single_corner_bias_does_not_trigger_setup_recommendation():
    # bias on only ONE corner -> should NOT be reported as a setup pattern
    # (that's corner-specific, not a car characteristic)
    session = SyntheticAdapter().load(
        n_corners=3, n_laps=3, seed=1,
        balance_bias={2: {"entry": 0.5}},
    )
    report = generate_recommendations(session.laps)
    setup_recs = [r for r in report.recommendations if r.category == RecommendationCategory.SETUP]
    assert setup_recs == []


def test_tyre_degradation_triggers_tyre_strategy_recommendation():
    session = SyntheticAdapter().load(n_corners=2, n_laps=8, grip_decay_per_lap=0.03, seed=1)
    report = generate_recommendations(session.laps)

    tyre_recs = [r for r in report.recommendations if r.category == RecommendationCategory.TYRE_STRATEGY]
    assert len(tyre_recs) == 1
    assert "degradation" in tyre_recs[0].title.lower()


def test_brake_fade_triggers_brake_system_recommendation():
    session = SyntheticAdapter().load(n_corners=2, n_laps=6, brake_fade_from_lap=4, seed=1)
    report = generate_recommendations(session.laps)

    brake_recs = [r for r in report.recommendations if r.category == RecommendationCategory.BRAKE_SYSTEM]
    assert len(brake_recs) >= 1
    assert "fade" in brake_recs[0].title.lower()


def test_recommendations_sorted_by_confidence_descending():
    session = SyntheticAdapter().load(
        n_corners=3, n_laps=6, seed=1,
        grip_decay_per_lap=0.03,
        brake_fade_from_lap=4,
        balance_bias={1: {"entry": 0.5}, 2: {"entry": 0.5}},
    )
    report = generate_recommendations(session.laps)
    confidences = [r.confidence for r in report.recommendations]
    assert confidences == sorted(confidences, reverse=True)
