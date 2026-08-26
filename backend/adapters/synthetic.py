"""
Synthetic telemetry generator.

Produces fake-but-physically-plausible laps with KNOWN ground truth
(corner count, corner locations, understeer/oversteer signature) so we
can unit-test detection logic against cases where we already know the
right answer. This is what CI runs against, and what we use for local
pipeline development without needing network access to FastF1's servers.

v2 additions (Phase 1):
- multi-lap generation with lap-to-lap noise, so consistency metrics
  (std dev of braking point, apex speed, etc.) have something real to
  measure instead of zero variance.
- injectable understeer/oversteer bias on specific corners/phases, so
  the Vehicle Balance module can be tested against a known signature
  rather than just "does it run without crashing."

v3 additions (Phase 2):
- gear/rpm channels (simple speed-banded lookup) so Powertrain module
  has something to analyze.
- grip_decay_per_lap: shared per-lap grip multiplier (reduces lat_g and
  achievable corner speed) so Tyre Intelligence has a known degradation
  trend to detect.
- brake_fade_from_lap: after this lap number, peak braking deceleration
  is reduced, so Brake Performance's fade detector has a known event.
"""

from __future__ import annotations

import math

import numpy as np

from backend.adapters.base import TelemetryAdapter
from backend.schema.models import (
    DataQuality,
    DataSource,
    Lap,
    Session,
    SessionMetadata,
    TelemetryFrame,
)

# corner phase labels used by the bias-injection API
ENTRY, MID, EXIT = "entry", "mid", "exit"


class SyntheticAdapter(TelemetryAdapter):
    source_name = "synthetic"

    def load(
        self,
        n_corners: int = 3,
        n_laps: int = 1,
        straight_length_m: float = 400.0,
        hz: float = 20.0,
        seed: int = 42,
        noise_std: float = 0.0,
        balance_bias: dict[int, dict[str, float]] | None = None,
        grip_decay_per_lap: float = 0.0,
        brake_fade_from_lap: int | None = None,
        speed_penalty: dict[int, float] | None = None,
    ) -> Session:
        """
        balance_bias: {corner_index (1-based): {"entry"|"mid"|"exit": multiplier}}
            multiplier < 1.0 on lat_g for that phase => understeer (car turns
            less than the steering input suggests it should)
            multiplier > 1.0 => oversteer (car rotates more than expected)
            Applied identically on every lap (it's a car/setup characteristic,
            not driver noise). Deliberately does NOT change actual speed —
            the balance classifier's whole method is comparing achieved lat_g
            against what steering+speed predict, so speed must stay
            independent of the injected bias for that signal to be testable.
        noise_std: fraction (e.g. 0.03) of jitter applied to braking point
            and steering amplitude, independently per lap, to simulate
            natural driver variance for consistency metrics.
        grip_decay_per_lap: fraction of grip lost per lap (e.g. 0.02 = 2%/lap).
            Reduces lat_g and achievable corner speed uniformly across the
            lap — simulates tyre degradation over a stint.
        brake_fade_from_lap: if set, peak braking deceleration drops ~15%
            from this lap number onward — simulates brake fade partway
            through a stint.
        speed_penalty: {corner_index (1-based): multiplier < 1.0} — directly
            reduces achievable corner speed (and therefore costs real lap
            time) in a specific corner. Separate from balance_bias on
            purpose: this is for testing lap-time-sensitivity's time
            attribution, not the balance classifier.
        """
        rng = np.random.default_rng(seed)
        balance_bias = balance_bias or {}
        speed_penalty = speed_penalty or {}

        laps: list[Lap] = []
        for lap_i in range(1, n_laps + 1):
            grip_factor = max(0.5, 1.0 - grip_decay_per_lap * (lap_i - 1))
            fade_factor = 0.85 if (brake_fade_from_lap and lap_i >= brake_fade_from_lap) else 1.0
            lap = self._build_lap(
                lap_number=lap_i,
                n_corners=n_corners,
                straight_length_m=straight_length_m,
                hz=hz,
                rng=rng,
                noise_std=noise_std,
                balance_bias=balance_bias,
                grip_factor=grip_factor,
                fade_factor=fade_factor,
                speed_penalty=speed_penalty,
            )
            laps.append(lap)

        return Session(
            metadata=SessionMetadata(
                source=DataSource.GENERIC_CSV,
                track="Synthetic Test Track",
                driver="SYN",
                session_type="Test",
            ),
            laps=laps,
        )

    def _build_lap(
        self, lap_number, n_corners, straight_length_m, hz, rng, noise_std, balance_bias,
        grip_factor=1.0, fade_factor=1.0, speed_penalty=None,
    ) -> Lap:
        dt = 1.0 / hz
        t = 0.0
        distance = 0.0
        speed = 250.0
        speed_penalty = speed_penalty or {}

        frame_dicts: list[dict] = []
        apex_indices: list[int] = []
        braking_start_indices: list[int] = []

        for corner_i in range(1, n_corners + 1):
            bias = balance_bias.get(corner_i, {})

            # per-lap noise: braking point jitter (meters, moves WHERE braking
            # starts by shortening/lengthening the preceding straight) and
            # steering amplitude jitter
            brake_point_jitter = rng.normal(0, noise_std) * straight_length_m if noise_std else 0.0
            effective_straight_length = max(50.0, straight_length_m + brake_point_jitter)
            steer_amp_jitter = 1.0 + (rng.normal(0, noise_std) if noise_std else 0.0)

            # --- straight (accelerating, mild positive long_g) ---
            # fixed ARC LENGTH like the corner/brake zones above -- otherwise
            # the estimated step count (based on entry speed) over/undershoots
            # depending on how fast the car was going into the straight, which
            # silently drifts total track distance lap-to-lap whenever entry
            # speed differs (e.g. due to grip decay changing prior corner exit
            # speed) -- exactly the kind of bug lap-time-sensitivity depends
            # on NOT having, since it assumes shared track distance geometry.
            n_straight_steps = 150
            ds_straight = effective_straight_length / n_straight_steps
            accel_ms2 = 8 / 3.6  # matches the original "+8 km/h per second" model
            speed_ms = speed / 3.6
            for _ in range(n_straight_steps):
                speed_ms_new = min(320 / 3.6, math.sqrt(max(0.0, speed_ms ** 2 + 2 * accel_ms2 * ds_straight)))
                avg_speed_ms = max(1.0, (speed_ms + speed_ms_new) / 2)
                dt_local = ds_straight / avg_speed_ms
                distance += ds_straight
                speed_ms = speed_ms_new
                speed = speed_ms * 3.6
                frame_dicts.append(self._frame(t, distance, speed, throttle=100, brake=0, steer=0, lat_g=0.1, long_g=0.3))
                t += dt_local

            # --- braking zone (heavy negative long_g) ---
            # fixed ARC LENGTH regardless of speed, so the corner-entry point
            # (post-braking) lands at the same track distance on every lap —
            # only the braking zone's speed PROFILE differs, not its length.
            brake_zone_length_m = 130.0
            brake_steps = 25
            ds_brake = brake_zone_length_m / brake_steps
            entry_speed = speed
            min_corner_speed = 110.0 * grip_factor  # less grip -> can't carry as much corner speed
            braking_start_indices.append(len(frame_dicts))
            for i in range(brake_steps):
                frac = i / brake_steps
                speed = entry_speed - (entry_speed - min_corner_speed) * frac
                distance += ds_brake
                dt_local = ds_brake / max(1.0, speed / 3.6)
                # ramp deceleration in/out at the edges of the braking zone, ~constant in the middle
                ramp = min(1.0, (i + 1) / 5, (brake_steps - i) / 5)
                frame_dicts.append(
                    self._frame(t, distance, speed, throttle=0, brake=90, steer=0, lat_g=0.2,
                                long_g=-1.3 * ramp * fade_factor)
                )
                t += dt_local

            # --- corner: turn-in -> apex -> exit, split into entry/mid/exit thirds ---
            # fixed ARC LENGTH (not fixed time-steps) -- physical corner geometry
            # doesn't change with how fast the car takes it, only the time spent
            # in it does. This is what keeps corner positions distance-aligned
            # across laps of different pace, which lap-time-sensitivity depends on.
            corner_arc_length_m = 90.0
            corner_steps = 30
            ds_corner = corner_arc_length_m / corner_steps
            corner_min_speed = None
            corner_apex_idx = None
            for i in range(corner_steps):
                frac = i / corner_steps
                phase = ENTRY if frac < 0.4 else MID if frac < 0.6 else EXIT
                phase_mult = bias.get(phase, 1.0)

                steer = 30 * math.sin(frac * math.pi) * steer_amp_jitter
                lat_g = 2.5 * math.sin(frac * math.pi) * phase_mult * grip_factor
                speed_local = min_corner_speed + (frac ** 2) * 20
                if corner_i in speed_penalty:
                    speed_local *= speed_penalty[corner_i]
                throttle = 0 if frac < 0.5 else (frac - 0.5) * 200
                corner_long_g = 0.0 if frac < 0.5 else 0.4 * ((frac - 0.5) / 0.5)
                distance += ds_corner
                dt_local = ds_corner / max(1.0, speed_local / 3.6)
                frame_dicts.append(
                    self._frame(
                        t, distance, speed_local, throttle=throttle, brake=0,
                        steer=steer, lat_g=lat_g, long_g=corner_long_g,
                    )
                )
                if corner_min_speed is None or speed_local < corner_min_speed:
                    corner_min_speed = speed_local
                    corner_apex_idx = len(frame_dicts) - 1
                t += dt_local
            apex_indices.append(corner_apex_idx)

            speed = frame_dicts[-1]["speed"]

        self._assign_gear_rpm(frame_dicts)
        available, missing = self._infer_available_channels(frame_dicts)
        frames = [TelemetryFrame(**fd) for fd in frame_dicts]

        return Lap(
            lap_number=lap_number,
            lap_time=t,
            is_valid=True,
            frames=frames,
            data_quality=DataQuality(
                sample_rate_hz=hz,
                available_channels=available,
                missing_channels=missing,
                notes=[
                    f"apex_frame_indices={','.join(map(str, apex_indices))}",
                    f"braking_start_indices={','.join(map(str, braking_start_indices))}",
                ],
            ),
        )

    # 8-speed gearbox approximation: (max speed for this gear, band low/high rpm)
    _GEAR_BANDS = [
        (90, 4000, 12000),
        (130, 5000, 12000),
        (165, 5500, 12000),
        (200, 6000, 12000),
        (230, 6500, 12000),
        (260, 7000, 12000),
        (290, 7500, 12000),
        (999, 8000, 12000),
    ]

    @classmethod
    def _assign_gear_rpm(cls, frame_dicts: list[dict]) -> None:
        """Simple speed-banded gear/rpm lookup — not a real gearbox model,
        just enough structure for the Powertrain module to have gear
        changes and rpm bands to analyze."""
        for fd in frame_dicts:
            speed = fd["speed"]
            gear = len(cls._GEAR_BANDS)
            for idx, (max_speed, rpm_lo, rpm_hi) in enumerate(cls._GEAR_BANDS, start=1):
                if speed <= max_speed:
                    gear = idx
                    # band_lo = previous band's max_speed (list is 0-indexed,
                    # so the band before enumerate-idx `idx` sits at list index idx-2)
                    band_lo = cls._GEAR_BANDS[idx - 2][0] if idx > 1 else 0
                    frac = (speed - band_lo) / max(1.0, max_speed - band_lo)
                    frac = min(1.0, max(0.0, frac))
                    fd["rpm"] = rpm_lo + frac * (rpm_hi - rpm_lo)
                    break
            else:
                gear = len(cls._GEAR_BANDS)
                fd["rpm"] = cls._GEAR_BANDS[-1][2]
            fd["gear"] = gear

    @staticmethod
    def _frame(t, distance, speed, throttle, brake, steer, lat_g, long_g=0.0) -> dict:
        return {
            "t": t,
            "distance": distance,
            "speed": speed,
            "throttle": throttle,
            "brake": brake,
            "steering_angle": steer,
            "lat_g": lat_g,
            "long_g": long_g,
            "gps_x": distance,
            "gps_y": 0.0,
        }
