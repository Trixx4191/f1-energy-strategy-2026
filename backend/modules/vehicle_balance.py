"""
Vehicle Balance Detection.

Classifies each corner phase (entry / mid / exit) as neutral, understeer,
or oversteer — inferred from the relationship between steering input and
the lateral G actually generated, not from any hardcoded label.

Physics / assumptions (explicit, per project policy):
- For a car following a given steering input at a given speed, a simple
  kinematic model predicts an "expected" lateral acceleration roughly
  proportional to steering_angle * speed^2 (low-speed-angle bicycle-model
  approximation — curvature ≈ steering_angle / wheelbase, and
  lat_accel = speed^2 * curvature).
- We don't know the car's real wheelbase/gain, so instead of assuming one,
  we CALIBRATE the proportionality constant k per lap: fit
  lat_g ≈ k * steering_angle * (speed/100)^2 by least squares over all
  corner frames in the lap, excluding the very low-steering frames (noise-
  dominated). This makes the model self-calibrating to whatever car/track
  combination the telemetry came from.
- residual = actual_lat_g - expected_lat_g, normalized by the corner's own
  peak expected lat_g to get a signed index roughly in [-1, 1].
    - residual_norm << 0 (below -UNDERSTEER_THRESHOLD): car generates LESS
      lateral G than the steering input predicts → tyres are not achieving
      the grip the input calls for → UNDERSTEER.
    - residual_norm >> 0 (above OVERSTEER_THRESHOLD): car generates MORE
      rotation than expected for the steering input → rear stepping out →
      OVERSTEER.
    - otherwise → NEUTRAL.
- This is a heuristic, not a full vehicle dynamics solve — it doesn't use
  yaw rate (often unavailable outside factory data) or tyre slip angles
  directly. If yaw_rate is present in a future source, refining this
  classification with it is a natural improvement — noted, not required
  for v1.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from backend.pipeline.segmentation import CornerSegment
from backend.schema.models import Lap

UNDERSTEER_THRESHOLD = 0.18
OVERSTEER_THRESHOLD = 0.18
MIN_STEER_FOR_CALIBRATION = 3.0  # degrees; frames below this are too noisy to calibrate on


class BalanceLabel(str, Enum):
    NEUTRAL = "neutral"
    UNDERSTEER = "understeer"
    OVERSTEER = "oversteer"


@dataclass
class PhaseBalance:
    label: BalanceLabel
    residual_norm: float
    confidence: float


@dataclass
class CornerBalance:
    corner_index: int
    entry: PhaseBalance
    mid: PhaseBalance
    exit: PhaseBalance
    calibration_k: float | None
    confidence: float
    notes: list[str]


def _calibrate_gain(steer: np.ndarray, speed: np.ndarray, lat_g: np.ndarray) -> float | None:
    """Least-squares fit of lat_g = k * steering_angle * (speed/100)^2."""
    x = steer * (speed / 100.0) ** 2
    mask = np.abs(steer) > MIN_STEER_FOR_CALIBRATION
    if mask.sum() < 5:
        return None
    x_fit = x[mask]
    y_fit = lat_g[mask]
    denom = np.sum(x_fit ** 2)
    if denom == 0:
        return None
    k = float(np.sum(x_fit * y_fit) / denom)
    return k


def _classify_phase(residual_norm: float, confidence: float) -> PhaseBalance:
    if residual_norm < -UNDERSTEER_THRESHOLD:
        label = BalanceLabel.UNDERSTEER
    elif residual_norm > OVERSTEER_THRESHOLD:
        label = BalanceLabel.OVERSTEER
    else:
        label = BalanceLabel.NEUTRAL
    return PhaseBalance(label=label, residual_norm=round(residual_norm, 3), confidence=confidence)


def compute_lap_balance_report(lap: Lap, corners: list[CornerSegment]) -> list[CornerBalance]:
    frames = lap.frames
    dq = lap.data_quality
    has_steer = "steering_angle" in dq.available_channels
    has_lat_g = "lat_g" in dq.available_channels

    speed = np.array([f.speed if f.speed is not None else 0.0 for f in frames])
    steer = np.array([f.steering_angle if f.steering_angle is not None else 0.0 for f in frames])
    lat_g = np.array([f.lat_g if f.lat_g is not None else 0.0 for f in frames])

    base_confidence = 1.0
    notes = []
    if not has_steer or not has_lat_g:
        base_confidence = 0.1
        notes.append("steering_angle or lat_g unavailable — balance detection unreliable")

    # calibrate gain across ALL corner frames in the lap (more stable than per-corner)
    corner_mask = np.zeros(len(frames), dtype=bool)
    for c in corners:
        corner_mask[c.turn_in_idx : c.exit_idx + 1] = True
    k = _calibrate_gain(steer[corner_mask], speed[corner_mask], lat_g[corner_mask]) if has_steer and has_lat_g else None

    if k is None and has_steer and has_lat_g:
        notes.append("could not calibrate steering-gain model (insufficient high-steering samples)")
        base_confidence = min(base_confidence, 0.3)

    results = []
    for c in corners:
        entry_end = c.turn_in_idx + int(0.4 * (c.exit_idx - c.turn_in_idx))
        mid_end = c.turn_in_idx + int(0.6 * (c.exit_idx - c.turn_in_idx))

        phases = {
            "entry": slice(c.turn_in_idx, entry_end + 1),
            "mid": slice(entry_end, mid_end + 1),
            "exit": slice(mid_end, c.exit_idx + 1),
        }

        phase_results = {}
        for name, sl in phases.items():
            if k is None:
                phase_results[name] = PhaseBalance(BalanceLabel.NEUTRAL, 0.0, 0.05)
                continue

            steer_p = steer[sl]
            speed_p = speed[sl]
            lat_g_p = lat_g[sl]
            if len(steer_p) == 0:
                phase_results[name] = PhaseBalance(BalanceLabel.NEUTRAL, 0.0, 0.1)
                continue

            expected = k * steer_p * (speed_p / 100.0) ** 2
            residual = lat_g_p - expected
            scale = np.max(np.abs(expected)) if np.max(np.abs(expected)) > 1e-3 else 1.0
            residual_norm = float(np.mean(residual) / scale)

            phase_confidence = base_confidence * min(1.0, len(steer_p) / 5.0)
            phase_results[name] = _classify_phase(residual_norm, round(phase_confidence, 2))

        results.append(
            CornerBalance(
                corner_index=c.corner_index,
                entry=phase_results["entry"],
                mid=phase_results["mid"],
                exit=phase_results["exit"],
                calibration_k=k,
                confidence=base_confidence,
                notes=list(notes),
            )
        )

    return results
