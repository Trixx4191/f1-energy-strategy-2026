"""
The v0 interface, per the plan (Section "Why This Is Not a Web App"):

    "$ python correlate_demo.py --tag v0.1-initial
     > Peak speed +7.4 km/h, harvest +2.1 MJ, Lesmo 1 min speed +6 km/h
     That sentence is your ticket to Phase 4."

Runs the plant over the real Suzuka track, correlates against the
(reduced-fidelity, see src/correlate.py) telemetry stand-in, audits the lap
against regs_2026.yaml, and prints ONE residual sentence plus the gate
table. No dashboard, no Streamlit, no war room.

Run:
    PYTHONPATH=$(pwd) python correlate_demo.py

19SEP2026: wired in driver.py's constant-deceleration braking/harvest
logic, which the first version of this demo didn't call at all -- that's
exactly why the very first run tripped the ERS fail-closed clamp (8.5 MJ
deploy vs. the 4.0 MJ cap): the driver was deploying flat-out with no
braking event anywhere to harvest back into. See docs/plan_reconciliation.md
"Known gap 5" for that earlier result, now closed below.
"""
import math

from src.config import VEHICLE, DEFAULT_REAL_TRACK_PATH
from src.track.segments import load_real_track, SegmentType
from src.track_distance import build_distance_grid
from src.energy.physics import AeroMode, corner_speed_limit_ms
from src.correlate import build_reduced_fidelity_telemetry, correlate_lap, print_gate_report
from src.regs_auditor import load_regs, audit_lap, LapAuditTrace, IllegalLapError
from src.plant import PlantState, step, aero_forces_n, V_TAPER_MS, V_MAX_OVERRIDE_MS
from src.driver import deploy_request_kw, x_mode_request, brake_request_newtons

ASSUMED_MAX_BRAKING_MS2 = 5.5 * 9.81  # ESTIMATE: typical F1 braking deceleration, ~5.5g


TAU_WING_S = 0.25
# Conservative, speed-independent lead distance: worst case is the fastest
# speed the car could be doing when it needs to have FINISHED retracting
# (3 time constants ~ settled) before an illegal zone starts. Using
# V_MAX_OVERRIDE_MS as the bound means this never under-estimates the
# distance needed, even on the fastest straight (Phase-4 defect category 4
# in the plan: "T1 entry nervous after X -> touch tau_wing", generalized
# here to "don't request retraction late in the first place").
X_MODE_RETRACT_LEAD_M = 3 * TAU_WING_S * V_MAX_OVERRIDE_MS


def build_x_legal_with_lookahead(grid, lead_m: float) -> list[bool]:
    """
    True at index i only if the zone is legal from s[i] all the way through
    s[i] + lead_m -- i.e. it's safe to still be in X-mode here because
    there's no upcoming illegal boundary within the wing's retraction
    distance. This is what driver.py's x_mode_request should actually be
    gated on, not raw grid.x_zone_legal[i]. O(n) via a prefix sum over
    "is legal" so an all-legal window check is a single subtraction.
    """
    n = len(grid.s)
    prefix = [0] * (n + 1)
    for i in range(n):
        prefix[i + 1] = prefix[i] + (1 if grid.x_zone_legal[i] else 0)

    out = [False] * n
    j = 0
    for i in range(n):
        if j < i:
            j = i
        while j < n and grid.s[j] - grid.s[i] <= lead_m:
            j += 1
        window_len = j - i
        out[i] = (prefix[j] - prefix[i]) == window_len if window_len > 0 else grid.x_zone_legal[i]
    return out


def build_apex_targets(track, grid):
    """
    For every corner segment on the grid, its (s, target_v) using this
    repo's own corner_speed_limit_ms physics (Z-mode: corners are always
    high-downforce). Returns a list sorted by s, consumed in order by the
    drive loop below as "the next apex ahead."
    """
    apexes = []
    s0 = 0.0
    for seg in track:
        if seg.seg_type == SegmentType.CORNER:
            v_target = corner_speed_limit_ms(seg.radius_m, AeroMode.Z_MODE, VEHICLE)
            apex_s = s0 + seg.length_m  # brake TO the apex at the segment's far end
            apexes.append((apex_s, v_target))
        s0 += seg.length_m
    return apexes


def run_open_loop_lap(track, grid, regs):
    """S9/S2: point-follower driver, full plant, one lap. Deliberately
    simple v0 -- correlating a driven lap, not inventing one. Now includes
    the constant-deceleration braking/harvest model from driver.py."""
    state = PlantState(v=60.0, soc_mj=VEHICLE.battery_capacity_mj, fuel_kg=100.0)
    sim_s, sim_v, sim_soc = [], [], []
    mgu_k_power, mgu_k_torque, fuel_flow, rpm_tr, x_active, x_legal = [], [], [], [], [], []

    apexes = build_apex_targets(track, grid)
    apex_idx = 0
    x_legal_safe = build_x_legal_with_lookahead(grid, X_MODE_RETRACT_LEAD_M)
    # Authoritative remaining-budget source is the REGS cap (4.0 MJ), not
    # config.py's separate max_deploy_energy_per_lap_mj (8.5 MJ) -- using
    # the looser config number here was the other reason the first run
    # blew the clamp so badly: it let the deploy heuristic think it had
    # more than twice the legal budget to spend.
    delta_soc_cap_mj = regs["ers"]["delta_soc_cap_mj_per_lap"]

    for i in range(len(grid.s) - 1):
        delta_s = grid.s[i + 1] - grid.s[i]
        legal = grid.x_zone_legal[i]
        legal_with_lead = x_legal_safe[i]
        s_now = grid.s[i]

        # advance to the next apex still ahead of us
        while apex_idx < len(apexes) - 1 and apexes[apex_idx][0] < s_now:
            apex_idx += 1
        next_apex_s, v_apex_target = apexes[apex_idx] if apexes else (math.inf, 0.0)

        brake_n = brake_request_newtons(
            s_now, next_apex_s, state.v, v_apex_target,
            ASSUMED_MAX_BRAKING_MS2, VEHICLE.mass_kg,
        )
        is_braking = brake_n > 0.0
        throttle = 0.0 if is_braking else 1.0

        deploy_kw = 0.0
        if not is_braking:
            deploy_kw = deploy_request_kw(
                throttle, delta_soc_cap_mj - state.budget.delta_soc_used_mj,
                state.v, VEHICLE.mgu_k_power_kw, V_TAPER_MS, V_MAX_OVERRIDE_MS,
            )
            # Clip the LAST partial step so it can't overshoot the cap:
            # deploy_request_kw only gates on/off at the remaining-budget
            # boundary, it doesn't taper down within a step. Without this,
            # the final step before the budget is exhausted can still push
            # slightly over (this repo's actual first result: 4.009 MJ vs.
            # the 4.000 MJ cap -- a Phase-4-style "regen/deploy limiter"
            # defect per the plan's own defect catalog, not a broken model).
            remaining_mj = delta_soc_cap_mj - state.budget.delta_soc_used_mj
            dt_estimate = delta_s / max(state.v, 1.0)
            step_demand_mj = deploy_kw * dt_estimate / 1000.0 / 0.95  # /eta_dis, matches plant.py
            if step_demand_mj > remaining_mj > 0:
                deploy_kw *= remaining_mj / step_demand_mj
        x_target = x_mode_request(legal_with_lead, throttle)

        # Mode-dependent aero, per the CURRENT (pre-step) wing-slew state --
        # not a fixed X-mode coefficient (that was a bug, see
        # docs/plan_reconciliation.md CHANGELOG tag v0.3).
        drag_n, downforce_n = aero_forces_n(state.v, state.delta_wing, VEHICLE)

        trace = step(
            state, delta_s,
            driver_brake_request_n=brake_n,
            pu_deploy_request_kw=deploy_kw,
            is_harvesting=is_braking,  # S9.1: harvest happens during braking events
            x_mode_target=x_target,
            drag_n=drag_n,
            downforce_n=downforce_n,
            rolling_resistance_n=VEHICLE.rolling_resistance_coeff * VEHICLE.mass_kg * 9.81,
            tau_wing_s=0.25,
            cfg=VEHICLE, regs=regs,
        )
        sim_s.extend(trace.s)
        sim_v.extend(trace.v)
        sim_soc.extend(trace.soc_mj)
        mgu_k_power.extend(trace.mgu_k_power_kw)
        mgu_k_torque.extend(trace.mgu_k_torque_nm)
        fuel_flow.extend(trace.fuel_flow_mj_h)
        rpm_tr.extend(trace.rpm)
        x_active.extend(trace.x_mode_active)
        x_legal.extend([legal] * len(trace.s))

    audit_trace = LapAuditTrace(
        delta_soc_mj=state.budget.delta_soc_used_mj,
        harvest_mj=state.budget.harvest_used_mj,
        mgu_k_power_kw_trace=mgu_k_power,
        mgu_k_torque_nm_trace=mgu_k_torque,
        fuel_flow_mj_h_trace=fuel_flow,
        rpm_trace=rpm_tr,
        x_mode_active_trace=x_active,
        x_mode_legal_trace=x_legal,
    )
    return sim_s, sim_v, sim_soc, audit_trace, state


def main():
    track = load_real_track(DEFAULT_REAL_TRACK_PATH)
    grid = build_distance_grid(track, delta_s=2.0)
    regs = load_regs()

    print(f"Track: {len(track)} segments, {grid.s[-1]:.0f} m (real Suzuka lap, VER Q11)\n")

    sim_s, sim_v, sim_soc, audit_trace, final_state = run_open_loop_lap(track, grid, regs)

    print(f"Lap totals: harvest {audit_trace.harvest_mj:.2f} MJ, "
          f"delta-SoC {audit_trace.delta_soc_mj:.2f} MJ "
          f"(caps: {regs['ers']['harvest_cap_mj_per_lap']:.1f} / "
          f"{regs['ers']['delta_soc_cap_mj_per_lap']:.1f} MJ)\n")

    try:
        audit_lap(audit_trace, regs)
        print("Regulation auditor: LEGAL LAP\n")
    except IllegalLapError as e:
        print(f"Regulation auditor: ILLEGAL LAP -- {e}\n")
        return

    telemetry = build_reduced_fidelity_telemetry(track)
    apexes = build_apex_targets(track, grid)
    result = correlate_lap(sim_s, sim_v, telemetry, sim_soc_mj=sim_soc, corner_apexes=apexes)
    print_gate_report(result)


if __name__ == "__main__":
    main()
