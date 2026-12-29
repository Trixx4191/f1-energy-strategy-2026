import pytest

from src.regs_auditor import (
    LapAuditTrace, audit_lap, load_regs, IllegalLapError, _fuel_flow_cap_at_rpm,
)


@pytest.fixture
def regs():
    return load_regs()


def _legal_trace() -> LapAuditTrace:
    return LapAuditTrace(
        delta_soc_mj=3.5,
        harvest_mj=6.0,
        mgu_k_power_kw_trace=[100.0, -200.0, 349.9],
        mgu_k_torque_nm_trace=[300.0, -450.0],
        fuel_flow_mj_h_trace=[2500.0],
        rpm_trace=[12000.0],
        x_mode_active_trace=[True, False],
        x_mode_legal_trace=[True, True],
    )


def test_legal_lap_passes(regs):
    audit_lap(_legal_trace(), regs)  # must not raise


def test_4_1_mj_delta_soc_lap_rejected(regs):
    """This is the Night-1 test: a 4.1 MJ delta-SoC lap MUST raise
    IllegalLapError. If this test doesn't exist, you don't have a model,
    you have a script."""
    trace = _legal_trace()
    trace.delta_soc_mj = 4.1
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "delta-SoC" in str(exc.value)
    assert "4.1" in str(exc.value)


def test_harvest_over_cap_rejected(regs):
    trace = _legal_trace()
    trace.harvest_mj = 9.5
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "harvest" in str(exc.value)


def test_mgu_k_power_over_cap_rejected(regs):
    trace = _legal_trace()
    trace.mgu_k_power_kw_trace = [351.0]
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "MGU-K power" in str(exc.value)


def test_mgu_k_negative_power_over_cap_rejected(regs):
    """Harvest direction must also be checked -- abs(), not just > cap."""
    trace = _legal_trace()
    trace.mgu_k_power_kw_trace = [-355.0]
    with pytest.raises(IllegalLapError):
        audit_lap(trace, regs)


def test_mgu_k_torque_over_cap_rejected(regs):
    trace = _legal_trace()
    trace.mgu_k_torque_nm_trace = [501.0]
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "torque" in str(exc.value)


def test_fuel_flow_over_cap_at_full_rpm_rejected(regs):
    trace = _legal_trace()
    trace.rpm_trace = [12000.0]
    trace.fuel_flow_mj_h_trace = [3001.0]
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "fuel flow" in str(exc.value)


def test_fuel_flow_rpm_schedule_derates_below_threshold(regs):
    """S11.2: below 10500 RPM the cap is reduced linearly. A flow that
    would be legal at full RPM must be rejected at half RPM."""
    trace = _legal_trace()
    trace.rpm_trace = [5250.0]          # half of 10500 threshold
    trace.fuel_flow_mj_h_trace = [2000.0]  # legal at full RPM, illegal at half
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "fuel flow" in str(exc.value)


def test_fuel_flow_cap_at_rpm_helper_matches_schedule(regs):
    fuel_regs = regs["fuel"]
    assert _fuel_flow_cap_at_rpm(10500, fuel_regs) == pytest.approx(3000.0)
    assert _fuel_flow_cap_at_rpm(5250, fuel_regs) == pytest.approx(1500.0)
    assert _fuel_flow_cap_at_rpm(15000, fuel_regs) == pytest.approx(3000.0)


def test_fuel_flow_at_zero_rpm_rejected(regs):
    """Fail-closed: 0 RPM (or a bogus negative reading) derates the cap to
    zero rather than falling through to the full-RPM cap."""
    assert _fuel_flow_cap_at_rpm(0.0, regs["fuel"]) == pytest.approx(0.0)
    assert _fuel_flow_cap_at_rpm(-100.0, regs["fuel"]) == pytest.approx(0.0)
    trace = _legal_trace()
    trace.rpm_trace = [0.0]
    trace.fuel_flow_mj_h_trace = [2000.0]
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "fuel flow" in str(exc.value)


def test_x_mode_outside_legal_zone_rejected(regs):
    trace = _legal_trace()
    trace.x_mode_active_trace = [True]
    trace.x_mode_legal_trace = [False]
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "X-mode" in str(exc.value)


def test_x_mode_in_legal_zone_is_fine(regs):
    trace = _legal_trace()
    trace.x_mode_active_trace = [True, True]
    trace.x_mode_legal_trace = [True, True]
    audit_lap(trace, regs)  # must not raise


def test_regs_yaml_has_all_required_keys(regs):
    """Guards against someone trimming regs_2026.yaml down to only the
    constraints that happen to bind at one circuit (analysis Finding 5)."""
    assert "ers" in regs and "mgu_k_torque_cap_nm" in regs["ers"]
    assert "fuel" in regs and "rpm_schedule" in regs["fuel"]
    assert "aero" in regs


def test_misaligned_x_mode_traces_rejected(regs):
    """An X-mode violation hidden past the end of a shorter legal-zone
    trace must not be silently dropped by zip()."""
    trace = _legal_trace()
    trace.x_mode_active_trace = [False, True]
    trace.x_mode_legal_trace = [True]
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "x_mode_legal_trace" in str(exc.value)


def test_misaligned_fuel_flow_and_rpm_traces_rejected(regs):
    trace = _legal_trace()
    trace.fuel_flow_mj_h_trace = [2500.0, 9999.0]
    trace.rpm_trace = [12000.0]
    with pytest.raises(IllegalLapError) as exc:
        audit_lap(trace, regs)
    assert "rpm_trace" in str(exc.value)
