from backend.adapters.synthetic import SyntheticAdapter
from backend.modules.powertrain import compute_lap_powertrain_report
from backend.schema.models import DataQuality, DataSource, Lap, SessionMetadata, TelemetryFrame


def test_shifts_detected_on_synthetic_lap():
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    report = compute_lap_powertrain_report(lap)

    assert report.confidence > 0.5
    assert len(report.shifts) > 0
    # every shift should actually change gear
    for s in report.shifts:
        assert s.from_gear != s.to_gear


def test_gear_usage_distance_roughly_covers_the_lap():
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    report = compute_lap_powertrain_report(lap)

    total_gear_distance = sum(report.gear_usage_distance_m.values())
    lap_distance = lap.frames[-1].distance
    # trapezoidal accounting should land close to total lap distance
    assert abs(total_gear_distance - lap_distance) / lap_distance < 0.05


def test_coast_segments_detected_at_corner_entry():
    # corner entry (throttle=0, brake=0 before the throttle-pickup point)
    # is exactly a coast condition under the synthetic model
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    report = compute_lap_powertrain_report(lap)

    assert len(report.coast_segments) > 0
    assert report.total_coast_distance_m > 0


def test_confidence_low_without_gear_rpm():
    session = SyntheticAdapter().load(n_corners=2, seed=1)
    lap = session.laps[0]
    lap.data_quality.available_channels = [
        c for c in lap.data_quality.available_channels if c not in ("gear", "rpm")
    ]
    report = compute_lap_powertrain_report(lap)

    assert report.confidence < 0.3
    assert report.shifts == []


def test_early_upshift_detected_on_constructed_case():
    # hand-built lap: shifts from 3rd to 4th gear at 9000 rpm, well below
    # the 11500 rpm target -- should be flagged as an early upshift
    frames = [
        TelemetryFrame(t=0.0, distance=0.0, speed=150, gear=3, rpm=9000, throttle=100, brake=0),
        TelemetryFrame(t=0.05, distance=2.0, speed=151, gear=4, rpm=6000, throttle=100, brake=0),
        TelemetryFrame(t=0.10, distance=4.0, speed=153, gear=4, rpm=6200, throttle=100, brake=0),
    ]
    lap = Lap(
        lap_number=1,
        lap_time=0.1,
        frames=frames,
        data_quality=DataQuality(available_channels=["speed", "gear", "rpm", "throttle", "brake"]),
    )

    report = compute_lap_powertrain_report(lap)
    assert len(report.shifts) == 1
    assert report.shifts[0].is_upshift is True
    assert report.early_upshifts == 1
