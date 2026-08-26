from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.brake import compute_brake_stint_report, compute_lap_brake_energy


def test_brake_energy_is_positive_and_plausible():
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    lap = session.laps[0]
    energies = compute_lap_brake_energy(lap)

    assert len(energies) == 3
    for e in energies:
        assert e.energy_kj > 0
        # sanity: a ~798kg car braking hard from ~300 to ~110 km/h dissipates
        # on the order of 1-4 MJ per zone (matches known real F1 heavy-braking
        # zones, e.g. Turn 1 at various circuits) -- not tens of kJ
        assert 100 < e.energy_kj < 5000


def test_thermal_proxy_rises_with_energy():
    session = SyntheticAdapter().load(n_corners=3, seed=1)
    lap = session.laps[0]
    energies = compute_lap_brake_energy(lap)
    for e in energies:
        assert e.thermal_proxy_c is not None
        assert e.thermal_proxy_c > 25.0  # above ambient after any braking event


def test_no_fade_on_clean_stint():
    session = SyntheticAdapter().load(n_corners=2, n_laps=6, seed=1)
    report = compute_brake_stint_report(session.laps)

    assert all(not f.fade_detected for f in report.fade_by_corner)


def test_injected_brake_fade_is_detected():
    session = SyntheticAdapter().load(n_corners=2, n_laps=6, brake_fade_from_lap=4, seed=1)
    report = compute_brake_stint_report(session.laps)

    assert any(f.fade_detected for f in report.fade_by_corner)
    for f in report.fade_by_corner:
        assert f.max_drop_pct > 0
