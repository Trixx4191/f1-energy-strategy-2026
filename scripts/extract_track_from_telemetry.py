"""
Builds a real-telemetry-derived track asset (data/tracks/*.json) from a
TracingInsights/2026 per-lap telemetry file.

Data source: https://github.com/TracingInsights/2026 (Apache-2.0, free,
no auth) — itself built from FastF1 + official F1 timing feeds. Not
included in this repo (it's a large multi-GB archive); clone it separately:

    git clone --depth 1 --filter=blob:none --sparse \
        https://github.com/TracingInsights/2026.git tracinginsights_2026
    cd tracinginsights_2026 && git sparse-checkout init --cone
    git sparse-checkout set "Japanese Grand Prix"

Then run this script pointing at a specific driver/lap telemetry file:

    python scripts/extract_track_from_telemetry.py \
        --input "../tracinginsights_2026/Japanese Grand Prix/Qualifying/VER/11_tel.json" \
        --output data/tracks/suzuka_2026_q_ver_lap11.json \
        --circuit "Suzuka International Racing Course" \
        --session "2026 Japanese Grand Prix, Qualifying, VER, Lap 11"

Method: resample the lap's distance/speed trace onto a uniform 2m grid,
smooth lightly, and find corner apexes as local minima in speed
(scipy.signal.find_peaks). Corner zones are a fixed 80m window around each
apex; straights fill the remainder. This is a real-but-coarsened extraction
— closely-spaced corners (e.g. Suzuka's esses) can merge into fewer
effective corners than the real circuit has. That's a documented
simplification of the *extraction*, not an error in the underlying
telemetry, and is noted in the output asset's `extraction_method` field.
"""

import argparse
import json

import numpy as np
from scipy.interpolate import interp1d
from scipy.signal import find_peaks

CORNER_HALF_WIDTH_M = 40.0
GRID_STEP_M = 2.0
SMOOTH_WINDOW = 5
MIN_PROMINENCE_KMH = 5
MIN_APEX_SEPARATION_M = 30.0


def smooth(x: np.ndarray, w: int) -> np.ndarray:
    return np.convolve(x, np.ones(w) / w, mode="same")


def extract_track(tel_path: str, circuit: str, session: str) -> dict:
    with open(tel_path) as f:
        tel = json.load(f)["tel"]

    dist = np.array(tel["distance"])
    speed = np.array(tel["speed"])
    brake = np.array(tel["brake"], dtype=float)

    order = np.argsort(dist)
    dist, speed, brake = dist[order], speed[order], brake[order]
    _, uniq_idx = np.unique(dist, return_index=True)
    dist, speed, brake = dist[uniq_idx], speed[uniq_idx], brake[uniq_idx]

    grid = np.arange(dist[0], dist[-1], GRID_STEP_M)
    speed_g = interp1d(dist, speed, kind="linear")(grid)
    brake_g = interp1d(dist, brake, kind="linear")(grid)
    speed_s = smooth(speed_g, SMOOTH_WINDOW)

    min_sep_steps = int(MIN_APEX_SEPARATION_M / GRID_STEP_M)
    minima, _ = find_peaks(-speed_s, prominence=MIN_PROMINENCE_KMH, distance=min_sep_steps)

    apex_positions = grid[minima]
    apex_speeds = speed_s[minima]
    apex_braking = [bool(brake_g[max(0, i - 10):i + 10].max() > 0.5) for i in minima]

    total_len = float(dist[-1])
    segments = []
    n = len(apex_positions)

    for i in range(n):
        apex = apex_positions[i]
        prev_apex_end = (apex_positions[i - 1] + CORNER_HALF_WIDTH_M) if i > 0 else 0.0
        straight_len = apex - CORNER_HALF_WIDTH_M - prev_apex_end
        if straight_len > 5:
            segments.append({"name": f"Straight {i+1}", "seg_type": "straight",
                              "length_m": round(float(straight_len), 1)})
        segments.append({"name": f"Corner {i+1}", "seg_type": "corner",
                          "length_m": CORNER_HALF_WIDTH_M * 2,
                          "apex_speed_kmh": round(float(apex_speeds[i]), 1),
                          "braking_zone": bool(apex_braking[i])})

    closing = total_len - (apex_positions[-1] + CORNER_HALF_WIDTH_M)
    if closing > 5:
        segments.append({"name": "Main straight (to start/finish)", "seg_type": "straight",
                          "length_m": round(float(closing), 1)})

    return {
        "source": "TracingInsights/2026 (github.com/TracingInsights/2026), Apache-2.0",
        "credit_chain": "FastF1 -> TracingInsights -> this repo",
        "session": session,
        "circuit": circuit,
        "total_length_m": round(total_len, 1),
        "extraction_method": (
            f"Corner apexes detected as local minima (scipy.signal.find_peaks, "
            f"prominence={MIN_PROMINENCE_KMH}km/h) in a {GRID_STEP_M:.0f}m-resampled, "
            f"{SMOOTH_WINDOW}-point-smoothed speed-vs-distance trace. Corner zones are a "
            f"fixed {CORNER_HALF_WIDTH_M*2:.0f}m window around each apex; straights fill "
            f"the remainder. This can coarsen closely-spaced corners into fewer effective "
            f"corners than the real circuit has -- a documented simplification of the "
            f"extraction, not an error in the underlying telemetry."
        ),
        "segments": segments,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Path to a *_tel.json telemetry file")
    parser.add_argument("--output", required=True, help="Where to write the track asset JSON")
    parser.add_argument("--circuit", required=True)
    parser.add_argument("--session", required=True)
    args = parser.parse_args()

    asset = extract_track(args.input, args.circuit, args.session)
    with open(args.output, "w") as f:
        json.dump(asset, f, indent=2)
    print(f"Wrote {args.output}: {len(asset['segments'])} segments, "
          f"{asset['total_length_m']:.1f}m total")
