"""
Regulation auditor — runs AFTER a lap and checks it against every hard clamp
in regs_2026.yaml.

This is deliberately separate from the physics model (plant.py): a fast lap
that violates a regulation is worthless for correlation, and a model that
only checks the subset of constraints that happen to bind at one circuit
isn't actually auditing compliance (see PDF addendum Finding 5 / S17).

Fail-closed by design: any violation raises IllegalLapError with the exact
constraint and the violating value. Nothing here silently clamps or warns.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REGS_PATH = Path(__file__).resolve().parent.parent / "regs_2026.yaml"


class IllegalLapError(Exception):
    """Raised when a simulated lap violates a hard 2026 regulatory clamp."""


def load_regs(path: Path = REGS_PATH) -> dict[str, Any]:
    with open(path) as f:
        return yaml.safe_load(f)


@dataclass
class LapAuditTrace:
    """
    Everything the auditor needs from one simulated lap. Traces are
    per-integration-step arrays (same length, aligned to distance or time);
    scalars are lap totals. Produced by plant.run_lap().
    """
    delta_soc_mj: float                  # net SoC change over the lap (deploy - harvest), signed: + = net deploy
    harvest_mj: float                    # total harvested this lap (always >= 0)
    mgu_k_power_kw_trace: list[float] = field(default_factory=list)     # signed: + motor, - generate
    mgu_k_torque_nm_trace: list[float] = field(default_factory=list)    # signed, crank-referenced
    fuel_flow_mj_h_trace: list[float] = field(default_factory=list)
    rpm_trace: list[float] = field(default_factory=list)
    x_mode_active_trace: list[bool] = field(default_factory=list)
    x_mode_legal_trace: list[bool] = field(default_factory=list)        # True where X-mode is legal at that point


def _fuel_flow_cap_at_rpm(rpm: float, fuel_regs: dict) -> float:
    """RPM-scheduled fuel-flow cap: below rpm_threshold, cap derates linearly
    (down to zero at 0 RPM -- a non-positive RPM must never unlock the full cap)."""
    cap = fuel_regs["max_flow_mj_per_h"]
    threshold = fuel_regs["rpm_schedule"]["rpm_threshold"]
    if rpm < threshold:
        return cap * (max(rpm, 0.0) / threshold)
    return cap


def _require_aligned(a: list, b: list, name_a: str, name_b: str) -> None:
    """Paired traces are zipped step-by-step; a length mismatch would
    silently skip the tail of the longer one, so refuse to certify it."""
    if len(a) != len(b):
        raise IllegalLapError(
            f"cannot audit: {name_a} has {len(a)} steps but {name_b} has {len(b)}"
        )


def audit_lap(trace: LapAuditTrace, regs: dict[str, Any] | None = None) -> None:
    """
    Raises IllegalLapError on the FIRST violation found, with the exact
    constraint name and violating value. Returns None (silently) if legal.
    Checks every clamp in regs_2026.yaml, not a hardcoded subset.
    """
    regs = regs or load_regs()
    ers = regs["ers"]
    fuel_regs = regs["fuel"]

    # --- delta-SoC per lap ---
    cap = ers["delta_soc_cap_mj_per_lap"]
    if trace.delta_soc_mj > cap + 1e-9:
        raise IllegalLapError(
            f"delta-SoC {trace.delta_soc_mj:.3f} MJ exceeds {cap:.3f} MJ cap "
            f"({ers['regulation']})"
        )

    # --- harvest per lap ---
    cap = ers["harvest_cap_mj_per_lap"]
    if trace.harvest_mj > cap + 1e-9:
        raise IllegalLapError(
            f"harvest {trace.harvest_mj:.3f} MJ exceeds {cap:.3f} MJ cap "
            f"({ers['regulation']})"
        )

    # --- MGU-K power at every step ---
    cap = ers["mgu_k_power_cap_kw"]
    for i, p in enumerate(trace.mgu_k_power_kw_trace):
        if abs(p) > cap + 1e-6:
            raise IllegalLapError(
                f"MGU-K power {p:.2f} kW exceeds {cap:.2f} kW cap at step {i} "
                f"({ers['regulation']})"
            )

    # --- MGU-K torque at every step ---
    cap = ers["mgu_k_torque_cap_nm"]
    for i, t in enumerate(trace.mgu_k_torque_nm_trace):
        if abs(t) > cap + 1e-6:
            raise IllegalLapError(
                f"MGU-K torque {t:.2f} Nm exceeds {cap:.2f} Nm cap at step {i} "
                f"({ers['regulation']})"
            )

    # --- fuel flow, RPM-scheduled ---
    _require_aligned(trace.fuel_flow_mj_h_trace, trace.rpm_trace, "fuel_flow_mj_h_trace", "rpm_trace")
    for i, (flow, rpm) in enumerate(zip(trace.fuel_flow_mj_h_trace, trace.rpm_trace)):
        allowed = _fuel_flow_cap_at_rpm(rpm, fuel_regs)
        if flow > allowed + 1e-6:
            raise IllegalLapError(
                f"fuel flow {flow:.2f} MJ/h exceeds {allowed:.2f} MJ/h cap "
                f"at step {i} (RPM={rpm:.0f}) ({fuel_regs['regulation']})"
            )

    # --- X-mode only in legal zones ---
    _require_aligned(trace.x_mode_active_trace, trace.x_mode_legal_trace,
                     "x_mode_active_trace", "x_mode_legal_trace")
    for i, (active, legal) in enumerate(zip(trace.x_mode_active_trace, trace.x_mode_legal_trace)):
        if active and not legal:
            raise IllegalLapError(
                f"X-mode active outside a legal zone at step {i} "
                f"({regs['aero']['regulation']})"
            )
