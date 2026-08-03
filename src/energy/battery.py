"""
Battery state-of-charge (SoC) model, and enforcement of the one hard coupling
rule in the 2026 regs that makes this problem genuinely constrained (not just
"deploy whenever you want"):

    Activating lift-off regen (harvesting) disables the active aero system.
    (2026 Technical Regulations — see README references.)

This means a segment cannot simultaneously harvest AND run Z-Mode/X-Mode
active aero — harvesting forces the car into a neutral/default aero state.
We model that neutral state as X-Mode-equivalent drag with no downforce
benefit, which is a conservative approximation (real neutral-state aero
values aren't public).
"""

from dataclasses import dataclass

from src.config import VehicleConfig
from src.energy.physics import AeroMode


@dataclass
class BatteryState:
    soc_mj: float
    capacity_mj: float

    @property
    def soc_fraction(self) -> float:
        return self.soc_mj / self.capacity_mj

    def clamp(self, cfg: VehicleConfig) -> "BatteryState":
        lo = cfg.soc_min_fraction * self.capacity_mj
        hi = cfg.soc_max_fraction * self.capacity_mj
        return BatteryState(soc_mj=min(max(self.soc_mj, lo), hi), capacity_mj=self.capacity_mj)


class InvalidPolicyError(ValueError):
    pass


def resolve_effective_aero_mode(requested_mode: AeroMode, is_harvesting: bool) -> AeroMode:
    """
    Enforces: harvesting (lift-off regen) disables active aero.
    If the segment is harvesting, the effective aero mode is forced to
    X_MODE (treated here as the neutral/default state) regardless of what
    was requested.
    """
    if is_harvesting:
        return AeroMode.X_MODE
    return requested_mode


def apply_energy_delta(battery: BatteryState, delta_mj: float, cfg: VehicleConfig,
                        strict: bool = False) -> BatteryState:
    """
    delta_mj > 0 => deploying (draining battery)
    delta_mj < 0 => harvesting (charging battery)

    By default this CLAMPS at the battery bounds rather than raising —
    mirrors real BMS behaviour: harvested energy beyond a full battery is
    dissipated as brake heat instead of banked, and deploy power tapers off
    as the store empties rather than the car being physically able to
    "overdraw." Pass strict=True (used by a couple of unit tests) to instead
    raise InvalidPolicyError, useful for explicitly testing bound logic.
    """
    new_soc = battery.soc_mj - delta_mj
    updated = BatteryState(soc_mj=new_soc, capacity_mj=battery.capacity_mj)
    clamped = updated.clamp(cfg)
    if strict and abs(clamped.soc_mj - new_soc) > 1e-6:
        raise InvalidPolicyError(
            f"Policy violates battery bounds: attempted SoC {new_soc:.3f}MJ "
            f"outside [{cfg.soc_min_fraction * battery.capacity_mj:.3f}, "
            f"{cfg.soc_max_fraction * battery.capacity_mj:.3f}]MJ"
        )
    return clamped
