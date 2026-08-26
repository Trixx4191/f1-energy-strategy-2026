from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.vehicle_balance import BalanceLabel, compute_lap_balance_report
from backend.pipeline.segmentation import segment_corners


def test_neutral_car_classified_as_neutral():
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    lap = session.laps[0]
    corners = segment_corners(lap)
    balance = compute_lap_balance_report(lap, corners)

    assert len(balance) == 3
    for c in balance:
        assert c.entry.label == BalanceLabel.NEUTRAL
        assert c.mid.label == BalanceLabel.NEUTRAL
        assert c.exit.label == BalanceLabel.NEUTRAL


def test_injected_entry_understeer_is_detected():
    # corner 2 has lat_g reduced to 50% during entry phase -> should read as understeer
    # (classifier sensitivity was swept manually: ~40% reduction sits right at the
    # detection threshold, 50% is clearly over it — see docs/vehicle_balance_calibration notes)
    session = SyntheticAdapter().load(
        n_corners=3, seed=1, balance_bias={2: {"entry": 0.5}}
    )
    lap = session.laps[0]
    corners = segment_corners(lap)
    balance = compute_lap_balance_report(lap, corners)

    biased_corner = next(c for c in balance if c.corner_index == 2)
    assert biased_corner.entry.label == BalanceLabel.UNDERSTEER

    # other corners should remain neutral -- the bias is corner-specific
    unbiased = [c for c in balance if c.corner_index != 2]
    for c in unbiased:
        assert c.entry.label == BalanceLabel.NEUTRAL


def test_injected_exit_oversteer_is_detected():
    # corner 1 has lat_g boosted 50% on exit -> should read as oversteer
    session = SyntheticAdapter().load(
        n_corners=3, seed=1, balance_bias={1: {"exit": 1.5}}
    )
    lap = session.laps[0]
    corners = segment_corners(lap)
    balance = compute_lap_balance_report(lap, corners)

    biased_corner = next(c for c in balance if c.corner_index == 1)
    assert biased_corner.exit.label == BalanceLabel.OVERSTEER


def test_confidence_low_without_required_channels():
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    lap.data_quality.available_channels = [
        c for c in lap.data_quality.available_channels if c != "lat_g"
    ]
    corners = segment_corners(lap)
    balance = compute_lap_balance_report(lap, corners)

    for c in balance:
        assert c.confidence < 0.5


def test_mid_corner_understeer_does_not_flag_entry_or_exit():
    session = SyntheticAdapter().load(
        n_corners=2, seed=1, balance_bias={1: {"mid": 0.5}}
    )
    lap = session.laps[0]
    corners = segment_corners(lap)
    balance = compute_lap_balance_report(lap, corners)

    biased_corner = next(c for c in balance if c.corner_index == 1)
    assert biased_corner.mid.label == BalanceLabel.UNDERSTEER
    assert biased_corner.entry.label == BalanceLabel.NEUTRAL
    assert biased_corner.exit.label == BalanceLabel.NEUTRAL
