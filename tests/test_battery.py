import pytest

from src.config import VEHICLE
from src.energy.battery import (
    BatteryState, apply_energy_delta, resolve_effective_aero_mode, InvalidPolicyError,
)
from src.energy.physics import AeroMode


def test_deploy_drains_battery():
    b = BatteryState(soc_mj=2.0, capacity_mj=VEHICLE.battery_capacity_mj)
    b2 = apply_energy_delta(b, delta_mj=0.5, cfg=VEHICLE)
    assert b2.soc_mj == pytest.approx(1.5)


def test_harvest_charges_battery():
    b = BatteryState(soc_mj=2.0, capacity_mj=VEHICLE.battery_capacity_mj)
    b2 = apply_energy_delta(b, delta_mj=-0.5, cfg=VEHICLE)
    assert b2.soc_mj == pytest.approx(2.5)


def test_overdraw_clamps_by_default():
    b = BatteryState(soc_mj=0.1, capacity_mj=VEHICLE.battery_capacity_mj)
    result = apply_energy_delta(b, delta_mj=5.0, cfg=VEHICLE)
    assert result.soc_mj == pytest.approx(VEHICLE.soc_min_fraction * VEHICLE.battery_capacity_mj)


def test_overdraw_raises_in_strict_mode():
    b = BatteryState(soc_mj=0.1, capacity_mj=VEHICLE.battery_capacity_mj)
    with pytest.raises(InvalidPolicyError):
        apply_energy_delta(b, delta_mj=5.0, cfg=VEHICLE, strict=True)


def test_overcharge_clamps_by_default():
    b = BatteryState(soc_mj=VEHICLE.battery_capacity_mj, capacity_mj=VEHICLE.battery_capacity_mj)
    result = apply_energy_delta(b, delta_mj=-2.0, cfg=VEHICLE)
    assert result.soc_mj == pytest.approx(VEHICLE.battery_capacity_mj)


def test_harvesting_forces_neutral_aero():
    # Regulation rule: activating lift-off regen disables active aero.
    assert resolve_effective_aero_mode(AeroMode.Z_MODE, is_harvesting=True) == AeroMode.X_MODE
    assert resolve_effective_aero_mode(AeroMode.Z_MODE, is_harvesting=False) == AeroMode.Z_MODE
    assert resolve_effective_aero_mode(AeroMode.X_MODE, is_harvesting=True) == AeroMode.X_MODE
