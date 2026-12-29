"""
Distance-based point-mass plant, integrated per the plan's S2.2/S2.3:
kinematics in distance (delta_s), energetics in time (dt = delta_s / v).

FORCE CONVENTION (PDF addendum S13 / analysis Finding 1) — read before
touching this file:

    Fx_tire = mechanical brake force only (driver-commanded), always <= 0.
              Zero unless the driver is on the brake pedal.
    Fx_PU   = net power-unit force at the contact patch (ICE + MGU-K).
              > 0 motoring/accelerating, < 0 regenerating (harvest).

    Acceleration phase: Fx_tire = 0, Fx_PU does all the work.
    Braking phase: Fx_tire <= 0 AND Fx_PU <= 0 may both be nonzero
                   (mechanical brakes + regen sharing the load).

A sign error here makes the car accelerate when it should brake, and makes
the ERS harvest negative energy (i.e. deploy) -- exactly the failure mode
this convention exists to prevent.

PER-LAP ERS BUDGET RESET (PDF addendum S15 / analysis Finding 3):
harvest_used_this_lap and delta_soc_used_this_lap are separate running
counters from the SoC state itself. SoC persists across laps; the counters
reset at s=0. Forgetting this makes multi-lap runs look like a physics
residual (SoC "walking off") when it's actually a bookkeeping bug.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.config import VehicleConfig, VEHICLE

ETA_DIS = 0.95     # discharge efficiency, S8.2
ETA_CHG = 0.95     # charge efficiency, S8.2
ETA_ICE = 0.50     # ICE thermal efficiency (fuel power -> shaft power), S6.2
M_EFF_FACTOR = 1.04     # rotational inertia factor, S3.2 (Finding: previously entirely absent)
V_TAPER_MS = 290.0 / 3.6      # S7.3
V_MAX_OVERRIDE_MS = 337.0 / 3.6
RPM_MAX = 15000.0
RPM_OPTIMAL = 11000.0
# ESTIMATE: proxy crank RPM ~ speed, not a real gear model (Known Gap 3,
# docs/plan_reconciliation.md). CALIBRATED 19SEP2026: the original value
# (55) never reached RPM_OPTIMAL at any realistic road speed -- even at
# 324 km/h (90 m/s) the proxy gave only 4950 RPM, 45% of RPM_OPTIMAL, so
# the ICE power curve delivered just 180 kW of its rated 400 kW at TOP
# SPEED. That silently starved propulsion across the whole lap (not a
# tire-grip or aero defect) and was the dominant cause of both the -5.9
# km/h peak-speed and -51.2 km/h corner-apex residuals seen in the first
# correlated run. A real gearbox keeps the engine near its power band for
# most of a lap by shifting; this proxy can't model gears, so instead it's
# calibrated so RPM_OPTIMAL is reached by ICE_FULL_POWER_SPEED_MS -- a
# representative "already in a sensible gear" road speed -- rather than
# left at an arbitrary, never-reached value. Below that speed (very slow
# corners/hairpins) power still tapers, which is directionally reasonable
# for v0. This is a placeholder for the gear-ratio table, not a fix for it.
ICE_FULL_POWER_SPEED_MS = 25.0  # ~90 km/h
CRANK_RPM_PER_MS = RPM_OPTIMAL / ICE_FULL_POWER_SPEED_MS


@dataclass
class ErsBudget:
    """Per-lap running counters. Reset at s=0 -- NOT the same as SoC itself."""
    harvest_used_mj: float = 0.0
    delta_soc_used_mj: float = 0.0     # net, signed: + deploy, - harvest

    def reset(self) -> None:
        self.harvest_used_mj = 0.0
        self.delta_soc_used_mj = 0.0


@dataclass
class PlantState:
    s: float = 0.0
    v: float = 0.0
    soc_mj: float = 0.0
    fuel_kg: float = 0.0
    delta_wing: float = 0.0            # 0 = Z-mode, 1 = X-mode, first-order lag target
    x_mode_target: float = 0.0
    budget: ErsBudget = field(default_factory=ErsBudget)


@dataclass
class LapTrace:
    s: list[float] = field(default_factory=list)
    v: list[float] = field(default_factory=list)
    soc_mj: list[float] = field(default_factory=list)
    mgu_k_power_kw: list[float] = field(default_factory=list)
    mgu_k_torque_nm: list[float] = field(default_factory=list)
    fuel_flow_mj_h: list[float] = field(default_factory=list)
    rpm: list[float] = field(default_factory=list)
    x_mode_active: list[bool] = field(default_factory=list)
    x_mode_legal: list[bool] = field(default_factory=list)


def crank_rpm_proxy(v: float) -> float:
    """ESTIMATE: proxy engine RPM as a function of speed only. Not a real
    gear model -- placeholder until a gear ratio table is added. Documented
    limitation, not silent guesswork (see docs/plan_reconciliation.md)."""
    return min(v * CRANK_RPM_PER_MS, RPM_MAX)


def ice_power_kw(rpm: float, cfg: VehicleConfig) -> float:
    """Flat-topped power curve, S6.1."""
    p_max = cfg.ice_power_kw
    if rpm < RPM_OPTIMAL:
        return p_max * max(rpm, 0.0) / RPM_OPTIMAL
    return p_max


def mgu_k_deploy_taper_kw(v: float, cap_kw: float) -> float:
    """S7.3 linear derate above v_taper."""
    if v < V_TAPER_MS:
        return cap_kw
    if v >= V_MAX_OVERRIDE_MS:
        return 0.0
    frac = (V_MAX_OVERRIDE_MS - v) / (V_MAX_OVERRIDE_MS - V_TAPER_MS)
    return cap_kw * max(0.0, min(1.0, frac))


def mgu_k_torque_nm(power_kw: float, rpm: float, torque_cap_nm: float) -> float:
    """P = T*omega -> T = P/omega. Torque-limited at low RPM, power-limited
    above ~6700 RPM crank per S7.2."""
    omega = max(rpm, 1.0) * 2 * 3.14159265 / 60.0
    t = (power_kw * 1000.0) / omega
    return max(-torque_cap_nm, min(torque_cap_nm, t))


def update_wing_slew(delta_wing: float, target: float, tau_s: float, dt: float) -> float:
    """First-order lag, S4.3: tau * d(delta_wing)/dt + delta_wing = target."""
    if tau_s <= 0:
        return target
    return delta_wing + (target - delta_wing) * (dt / tau_s)


def aero_forces_n(v: float, delta_wing: float, cfg: VehicleConfig) -> tuple[float, float]:
    """
    Drag and downforce (N), interpolated by the CONTINUOUS wing-slew state
    (0 = Z-mode/high-drag/high-downforce, 1 = X-mode/low-drag/low-downforce)
    rather than a fixed mode -- so a car mid-transition gets intermediate
    drag/downforce, not an all-or-nothing snap. CALIBRATED 19SEP2026:
    replaces a bug where the caller (correlate_demo.py) hardcoded
    drag_n to the X-mode (low-drag) coefficient everywhere, including in
    corners/braking zones, and hardcoded downforce_n to 0.0 entirely --
    which silently removed the downforce-derived grip ceiling the corner-
    apex targets (corner_speed_limit_ms) are calibrated against. See
    docs/plan_reconciliation.md CHANGELOG, tag v0.3.
    """
    cd = cfg.drag_coeff_z_mode + delta_wing * (cfg.drag_coeff_x_mode - cfg.drag_coeff_z_mode)
    cl = cfg.downforce_coeff_z_mode + delta_wing * (cfg.downforce_coeff_x_mode - cfg.downforce_coeff_z_mode)
    q = 0.5 * cfg.air_density_kg_m3 * cfg.frontal_area_m2 * v ** 2
    return cd * q, cl * q


def step(
    state: PlantState,
    delta_s: float,
    driver_brake_request_n: float,   # >= 0, mechanical brake demand from driver.py
    pu_deploy_request_kw: float,     # driver-requested electrical deploy, >=0
    is_harvesting: bool,
    x_mode_target: float,
    drag_n: float,
    downforce_n: float,
    rolling_resistance_n: float,
    tau_wing_s: float,
    cfg: VehicleConfig,
    regs: dict,
) -> LapTrace:
    """
    Advances the plant by one delta_s step using the S13 force convention.
    Returns a single-step LapTrace fragment (caller accumulates).
    """
    v = max(state.v, 1.0)
    dt = delta_s / v

    state.delta_wing = update_wing_slew(state.delta_wing, x_mode_target, tau_wing_s, dt)
    rpm = crank_rpm_proxy(v)

    fuel_flow_cap_kw = regs["fuel"]["max_flow_mj_per_h"] / 3.6
    if rpm < regs["fuel"]["rpm_schedule"]["rpm_threshold"]:
        fuel_flow_cap_kw *= rpm / regs["fuel"]["rpm_schedule"]["rpm_threshold"]
    # The cap limits FUEL power; shaft power is that times thermal efficiency.
    p_ice_kw = min(ice_power_kw(rpm, cfg), fuel_flow_cap_kw * ETA_ICE)

    is_braking = driver_brake_request_n > 0

    # --- Fx_tire: mechanical brake ONLY, always <= 0, zero unless braking ---
    fx_tire = -driver_brake_request_n if is_braking else 0.0

    # --- Fx_PU: net PU force, sign per S13 ---
    mgu_k_cap_kw = regs["ers"]["mgu_k_power_cap_kw"]
    if is_harvesting and is_braking:
        # Regen shares the braking load; deploy is not requested while harvesting.
        harvest_kw = min(mgu_k_cap_kw, mgu_k_deploy_taper_kw(v, mgu_k_cap_kw))
        mgu_k_power_kw_signed = -harvest_kw
        fx_pu = -(harvest_kw * 1000.0) / v
        p_ice_kw = 0.0  # coasting/braking, ICE not driving
    else:
        deploy_kw = min(max(0.0, pu_deploy_request_kw), mgu_k_deploy_taper_kw(v, mgu_k_cap_kw))
        mgu_k_power_kw_signed = deploy_kw
        p_total_kw = p_ice_kw + deploy_kw
        fx_pu = (p_total_kw * 1000.0) / v

    fx_tire_n_total = fx_tire  # mechanical only, per S13
    net_f = fx_tire_n_total + fx_pu - drag_n - rolling_resistance_n
    m_eff = M_EFF_FACTOR * (cfg.mass_kg + state.fuel_kg)
    a_x = net_f / m_eff
    v_new = max(v + a_x * dt, 1.0)

    # --- energy integration, time-based (S2.3) ---
    torque_nm = mgu_k_torque_nm(mgu_k_power_kw_signed, rpm, regs["ers"]["mgu_k_torque_cap_nm"])
    d_soc_mj = 0.0
    if mgu_k_power_kw_signed >= 0:
        d_soc_mj = -(mgu_k_power_kw_signed * 1000.0 * dt) / ETA_DIS / 1e6
    else:
        d_soc_mj = (-mgu_k_power_kw_signed * 1000.0 * dt) * ETA_CHG / 1e6

    # d_soc_mj > 0 => SoC increased => harvesting happened this step.
    # d_soc_mj < 0 => SoC decreased => deploy happened this step.
    if d_soc_mj > 0:
        state.budget.harvest_used_mj += d_soc_mj
    else:
        state.budget.delta_soc_used_mj += -d_soc_mj  # net deploy, positive-accumulating (S8.1 "usable energy")

    state.soc_mj += d_soc_mj
    fuel_flow_mj_h = p_ice_kw / ETA_ICE * 3.6
    mdot_fuel_kg_s = (fuel_flow_mj_h / 3.6) / regs["fuel"]["lhv_mj_per_kg"] / 1000.0
    state.fuel_kg = max(0.0, state.fuel_kg - mdot_fuel_kg_s * dt)

    state.v = v_new
    state.s += delta_s
    state.x_mode_target = x_mode_target

    trace = LapTrace()
    trace.s.append(state.s)
    trace.v.append(state.v)
    trace.soc_mj.append(state.soc_mj)
    trace.mgu_k_power_kw.append(mgu_k_power_kw_signed)
    trace.mgu_k_torque_nm.append(torque_nm)
    trace.fuel_flow_mj_h.append(fuel_flow_mj_h)
    trace.rpm.append(rpm)
    trace.x_mode_active.append(state.delta_wing > 0.5)
    return trace


def reset_for_new_lap(state: PlantState) -> None:
    """Call at s=0 / timing-line crossing. Zeros the per-lap ERS budget
    counters WITHOUT touching SoC or fuel, which persist across laps
    (PDF addendum S15)."""
    state.s = 0.0
    state.budget.reset()
