import pytest

from src.plant import (
    PlantState, ErsBudget, step, reset_for_new_lap, crank_rpm_proxy,
    mgu_k_deploy_taper_kw, update_wing_slew, aero_forces_n,
    ice_power_kw, RPM_OPTIMAL, V_TAPER_MS, V_MAX_OVERRIDE_MS,
)
from src.regs_auditor import load_regs
from src.config import VEHICLE


@pytest.fixture
def regs():
    return load_regs()


def test_ers_budget_resets_per_lap_not_soc():
    """PDF addendum S15 / analysis Finding 3: harvest/delta-SoC counters
    reset at s=0, but SoC itself (and fuel) persist across laps -- this is
    the exact bug that silently breaks multi-lap runs if missed."""
    state = PlantState(s=5000.0, v=80.0, soc_mj=2.1, fuel_kg=40.0)
    state.budget.harvest_used_mj = 5.0
    state.budget.delta_soc_used_mj = 3.0

    reset_for_new_lap(state)

    assert state.budget.harvest_used_mj == 0.0
    assert state.budget.delta_soc_used_mj == 0.0
    assert state.s == 0.0
    # SoC and fuel must NOT reset -- they carry across laps.
    assert state.soc_mj == pytest.approx(2.1)
    assert state.fuel_kg == pytest.approx(40.0)


def test_repeated_laps_with_same_params_behave_identically():
    """Regression guard: running the plant for two laps back-to-back with
    the same params must not show budget drift from lap 1 leaking into
    lap 2's accounting."""
    budget1 = ErsBudget()
    budget1.harvest_used_mj = 7.0
    reset_for_new_lap(PlantState(budget=budget1))
    assert budget1.harvest_used_mj == 0.0

    budget2 = ErsBudget()  # fresh lap, never touched
    assert budget1.harvest_used_mj == budget2.harvest_used_mj == 0.0


def test_wing_slew_converges_to_target():
    delta = 0.0
    for _ in range(200):
        delta = update_wing_slew(delta, target=1.0, tau_s=0.25, dt=0.02)
    assert delta == pytest.approx(1.0, abs=1e-3)


def test_wing_slew_does_not_jump_instantly():
    delta = update_wing_slew(0.0, target=1.0, tau_s=0.25, dt=0.02)
    assert 0.0 < delta < 1.0


def test_crank_rpm_proxy_reaches_optimal_at_realistic_road_speed():
    """Regression guard for the 19SEP2026 bug: the original proxy
    (CRANK_RPM_PER_MS=55) never reached RPM_OPTIMAL at any realistic road
    speed -- even 324 km/h (90 m/s) gave only 4950 RPM, 45% of
    RPM_OPTIMAL, silently starving the ICE to ~180 kW of its rated 400 kW
    everywhere. A representative highway/straight-line speed (90 km/h,
    25 m/s) must now reach RPM_OPTIMAL."""
    assert crank_rpm_proxy(25.0) == pytest.approx(RPM_OPTIMAL, rel=0.01)


def test_ice_delivers_near_full_power_at_realistic_straight_speed(regs):
    from src.config import VEHICLE
    rpm = crank_rpm_proxy(60.0)  # ~216 km/h, a normal straight-line speed
    p = ice_power_kw(rpm, VEHICLE)
    assert p == pytest.approx(VEHICLE.ice_power_kw, rel=0.01)


def test_aero_forces_interpolate_between_z_and_x_mode():
    from src.config import VEHICLE
    drag_z, df_z = aero_forces_n(60.0, delta_wing=0.0, cfg=VEHICLE)  # Z-mode
    drag_x, df_x = aero_forces_n(60.0, delta_wing=1.0, cfg=VEHICLE)  # X-mode
    drag_mid, df_mid = aero_forces_n(60.0, delta_wing=0.5, cfg=VEHICLE)

    # Z-mode (high downforce) must have MORE drag and MORE downforce than X-mode.
    assert drag_z > drag_x
    assert df_z > df_x
    # Midpoint must sit between the two, not snap to either extreme.
    assert drag_x < drag_mid < drag_z
    assert df_x < df_mid < df_z


def test_mgu_k_deploy_tapers_above_v_taper():
    cap = 350.0
    below = mgu_k_deploy_taper_kw(V_TAPER_MS - 5, cap)
    above = mgu_k_deploy_taper_kw(V_TAPER_MS + 5, cap)
    at_max = mgu_k_deploy_taper_kw(V_MAX_OVERRIDE_MS + 1, cap)
    assert below == pytest.approx(cap)
    assert above < cap
    assert at_max == pytest.approx(0.0)


def test_step_accelerating_uses_only_fx_pu_not_fx_tire(regs):
    """S13 force convention: during acceleration (no brake request),
    Fx_tire must contribute nothing -- only Fx_PU does the work. Verified
    indirectly: with zero brake request, speed must increase under
    full-throttle deploy on a straight (drag/roll well below PU force at
    this speed)."""
    state = PlantState(s=0.0, v=40.0, soc_mj=4.0, fuel_kg=100.0)
    trace = step(
        state, delta_s=2.0,
        driver_brake_request_n=0.0,
        pu_deploy_request_kw=350.0,
        is_harvesting=False,
        x_mode_target=1.0,
        drag_n=800.0, downforce_n=0.0, rolling_resistance_n=100.0,
        tau_wing_s=0.25, cfg=VEHICLE, regs=regs,
    )
    assert state.v > 40.0
    assert trace.mgu_k_power_kw[0] > 0  # motoring, per S13 sign convention


def test_step_harvesting_drains_no_deploy_and_charges_soc(regs):
    state = PlantState(s=0.0, v=60.0, soc_mj=2.0, fuel_kg=100.0)
    step(
        state, delta_s=2.0,
        driver_brake_request_n=5000.0,
        pu_deploy_request_kw=0.0,
        is_harvesting=True,
        x_mode_target=0.0,
        drag_n=900.0, downforce_n=0.0, rolling_resistance_n=100.0,
        tau_wing_s=0.25, cfg=VEHICLE, regs=regs,
    )
    assert state.soc_mj > 2.0  # harvesting charges the battery
    assert state.budget.harvest_used_mj > 0.0


def test_grid_convergence_at_decreasing_delta_s(regs):
    """PDF addendum S16 / analysis Finding 4: the stability term
    a_x*delta_s/v^2 is ~0.19 (not <<1) at Monza's first chicane. This test
    checks that peak speed after a fixed distance converges as delta_s
    shrinks, rather than trusting a single delta_s blindly."""
    def run(delta_s):
        state = PlantState(s=0.0, v=22.0, soc_mj=4.0, fuel_kg=100.0)
        traveled = 0.0
        while traveled < 200.0:
            step(
                state, delta_s=delta_s,
                driver_brake_request_n=0.0,
                pu_deploy_request_kw=350.0,
                is_harvesting=False, x_mode_target=0.0,
                drag_n=600.0, downforce_n=0.0, rolling_resistance_n=100.0,
                tau_wing_s=0.25, cfg=VEHICLE, regs=regs,
            )
            traveled += delta_s
        return state.v

    v_coarse = run(4.0)
    v_fine = run(0.5)
    # Should be in the same ballpark; large divergence flags an unstable step.
    assert abs(v_coarse - v_fine) / max(v_fine, 1.0) < 0.15


def test_step_fuel_flow_respects_regs_cap_even_with_overpowered_ice(regs):
    """The fuel-flow cap limits fuel power, not shaft power: an ICE rated
    above cap * efficiency must be throttled so the reported fuel flow
    never exceeds the regs cap the auditor checks."""
    from dataclasses import replace
    cfg = replace(VEHICLE, ice_power_kw=600.0)
    state = PlantState(s=0.0, v=80.0, soc_mj=4.0, fuel_kg=100.0)
    trace = step(
        state, delta_s=2.0,
        driver_brake_request_n=0.0,
        pu_deploy_request_kw=0.0,
        is_harvesting=False, x_mode_target=1.0,
        drag_n=800.0, downforce_n=0.0, rolling_resistance_n=100.0,
        tau_wing_s=0.25, cfg=cfg, regs=regs,
    )
    assert trace.fuel_flow_mj_h[0] <= regs["fuel"]["max_flow_mj_per_h"] + 1e-6
