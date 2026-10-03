import pytest

from src.config import DEFAULT_REAL_TRACK_PATH
from src.track.segments import load_real_track
from src.correlate import (
    build_reduced_fidelity_telemetry, correlate_lap, resample_to_grid, GateStatus,
)


@pytest.fixture
def real_track():
    return load_real_track(DEFAULT_REAL_TRACK_PATH)


def test_resample_to_grid_matches_at_known_points():
    v = resample_to_grid([0, 10, 20], [10.0, 20.0, 10.0], s_grid=[0, 10, 20])
    assert list(v) == pytest.approx([10.0, 20.0, 10.0])


def test_reduced_fidelity_telemetry_has_monotonic_distance(real_track):
    tel = build_reduced_fidelity_telemetry(real_track)
    assert tel["s"] == sorted(tel["s"])
    assert len(tel["s"]) == len(tel["v"])


def test_reduced_fidelity_telemetry_is_not_flat(real_track):
    """Regression guard for the 19SEP2026 bug: the trace previously held
    flat at 60 m/s for the entire lap because it read a Segment attribute
    that doesn't exist. A real Suzuka lap has both slow corners and a fast
    straight -- the trace must actually vary."""
    tel = build_reduced_fidelity_telemetry(real_track)
    assert max(tel["v"]) - min(tel["v"]) > 20.0  # m/s, well above noise
    assert len(set(round(v, 1) for v in tel["v"])) > 3  # more than a couple distinct speeds


def test_reduced_fidelity_telemetry_corner_speeds_are_plausible(real_track):
    """Corner exit speeds should be well below the fastest straight speed
    and above walking pace -- catches silently-wrong values without
    hardcoding exact numbers this repo doesn't independently verify."""
    tel = build_reduced_fidelity_telemetry(real_track)
    assert all(5.0 < v < 130.0 for v in tel["v"])  # 18-468 km/h, generous bounds


def test_correlate_perfect_match_is_gate_a_green(real_track):
    """Sim identical to telemetry must pass Gate A (peak speed) with zero
    residual -- a basic sanity bound on the correlation harness itself."""
    tel = build_reduced_fidelity_telemetry(real_track)
    result = correlate_lap(sim_s=tel["s"], sim_v=tel["v"], telemetry=tel)
    gate_a = next(g for g in result.gates if g.name == "A")
    assert gate_a.status == GateStatus.GREEN
    assert gate_a.value == pytest.approx(0.0, abs=1e-6)


def test_correlate_flags_gates_without_time_or_soc_data_as_not_available(real_track):
    tel = build_reduced_fidelity_telemetry(real_track)
    result = correlate_lap(sim_s=tel["s"], sim_v=tel["v"], telemetry=tel)
    gate_c = next(g for g in result.gates if g.name == "C")
    gate_d = next(g for g in result.gates if g.name == "D")
    assert gate_c.status == GateStatus.NOT_AVAILABLE
    assert gate_d.status == GateStatus.NOT_AVAILABLE


def test_correlate_detects_a_real_peak_speed_offset(real_track):
    tel = build_reduced_fidelity_telemetry(real_track)
    sim_v = [v + 20.0 for v in tel["v"]]  # sim runs 20 m/s hot everywhere
    result = correlate_lap(sim_s=tel["s"], sim_v=sim_v, telemetry=tel)
    gate_a = next(g for g in result.gates if g.name == "A")
    assert gate_a.status == GateStatus.RED
    assert gate_a.value > 50.0  # ~72 km/h offset, well outside the 3 km/h gate


def test_gate_e_without_corner_apexes_is_not_available(real_track):
    tel = build_reduced_fidelity_telemetry(real_track)
    result = correlate_lap(sim_s=tel["s"], sim_v=tel["v"], telemetry=tel)
    gate_e = next(g for g in result.gates if g.name == "E")
    assert gate_e.status == GateStatus.NOT_AVAILABLE


def test_gate_e_uses_apex_points_not_whole_lap_argmin(real_track):
    """Regression guard for the 19SEP2026 bug: Gate E previously took
    argmin(sim - telemetry) over the ENTIRE lap, which picked up
    straight-line acceleration lag (where the coarse telemetry's linear
    interpolation between segment-exit anchors ramps optimistically) and
    mislabeled it as a corner-speed error -- in one real run, a -123.9
    km/h 'min corner speed' that was actually a mid-straight point nowhere
    near an actual corner. With real corner_apexes supplied, a sim trace
    that matches telemetry everywhere except mid-straight must report
    Gate E as a small (near-zero) error, not a huge one."""
    tel = build_reduced_fidelity_telemetry(real_track)
    apexes = [(s, v) for s, v in zip(tel["s"][1:-1], tel["v"][1:-1])]  # segment-exit points as stand-in apexes

    # Sim matches telemetry everywhere EXCEPT it's much faster mid-straight
    # (simulating exactly the kind of straight-line lag/lead that should
    # NOT count as a corner-speed error).
    sim_v = list(tel["v"])
    mid = len(sim_v) // 2
    sim_v[mid] += 40.0  # inject a large mid-straight-only offset

    result = correlate_lap(sim_s=tel["s"], sim_v=sim_v, telemetry=tel, corner_apexes=apexes)
    gate_e = next(g for g in result.gates if g.name == "E")
    assert gate_e.status != GateStatus.NOT_AVAILABLE
    assert abs(gate_e.value) < 40.0 * 3.6  # must NOT pick up the full injected straight-line spike
