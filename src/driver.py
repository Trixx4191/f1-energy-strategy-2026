"""
Point-follower driver model, S9.1, plus the v0 deploy heuristic that
closes the "no deploy strategy is defined" gap (PDF addendum S14 /
analysis Finding 2).

Deliberately simple. This correlates a driven lap, it does not invent one.
Wrong in a known way (same philosophy as the constant-deceleration braking
model), not wrong in an undefined way.
"""

from __future__ import annotations

from dataclasses import dataclass


def deploy_request_kw(
    throttle: float,
    remaining_delta_soc_budget_mj: float,
    v: float,
    mgu_k_cap_kw: float,
    v_taper_ms: float,
    v_max_override_ms: float,
) -> float:
    """
    v0 deploy heuristic (PDF addendum S14.1):
        Deploy at maximum available power whenever throttle >= 100% AND
        remaining lap delta-SoC budget > 0. Taper near v_taper per S7.3.
        Do not modulate deploy for strategy (fuel-save, tow, defending) in v0.

    This is obviously wrong compared to a real driver's strategic deploy
    map -- it's a placeholder that makes Gate A (peak speed) well-defined,
    not a claim about real driver behavior.
    """
    if throttle < 0.999 or remaining_delta_soc_budget_mj <= 0:
        return 0.0
    if v < v_taper_ms:
        return mgu_k_cap_kw
    if v >= v_max_override_ms:
        return 0.0
    frac = (v_max_override_ms - v) / (v_max_override_ms - v_taper_ms)
    return mgu_k_cap_kw * max(0.0, min(1.0, frac))


def x_mode_request(zone_x_legal: bool, throttle: float) -> float:
    """S9.1: request X-mode only in a legal zone and at high throttle.
    Returns the wing-slew TARGET (0 = Z, 1 = X); actual transition is
    governed by the wing-slew tau in plant.py, not instantaneous."""
    return 1.0 if (zone_x_legal and throttle > 0.9) else 0.0


@dataclass
class BrakingPlan:
    """Precomputed brake-request distances for one lap, from the
    constant-deceleration backward pass (S9.1)."""
    brake_from_s: list[float]
    target_v_at_s: list[float]


def constant_deceleration_braking_point(
    v_current: float, v_target: float, a_x_brake_ms2: float
) -> float:
    """
    Distance (m) before the target point at which the driver must start
    braking to reach v_target from v_current under a_x_brake_ms2 (positive
    magnitude of deceleration). S9.1: 'work backwards from the apex.'
    """
    if v_current <= v_target:
        return 0.0
    return (v_current ** 2 - v_target ** 2) / (2.0 * max(a_x_brake_ms2, 1e-6))


def brake_request_newtons(
    s: float, next_apex_s: float, v_current: float, v_apex_target: float,
    a_x_brake_ms2: float, mass_kg: float,
) -> float:
    """Returns mechanical brake force demand (>=0) at distance s, given the
    upcoming apex. Zero if not yet in the braking window."""
    dist_to_apex = next_apex_s - s
    if dist_to_apex <= 0:
        return 0.0
    brake_dist = constant_deceleration_braking_point(v_current, v_apex_target, a_x_brake_ms2)
    if dist_to_apex > brake_dist:
        return 0.0
    return mass_kg * a_x_brake_ms2
