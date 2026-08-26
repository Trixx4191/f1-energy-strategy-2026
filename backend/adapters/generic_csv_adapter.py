"""
Generic CSV Adapter.

For telemetry from a source with no dedicated adapter — any tool that can
export to CSV. This is deliberately the most permissive adapter: you can
hand it an explicit column_mapping (canonical_field -> your CSV's header
name), or let it try to auto-detect the mapping from common header naming
conventions via `infer_column_mapping()`.

This IS the backend logic behind the "column-mapping wizard" UI described
in the project plan — a frontend would call `list_csv_columns()` to show
the user their headers, call `infer_column_mapping()` to pre-fill guesses,
let the user correct them, then call `load()` with the confirmed mapping.
None of that requires a UI to work or be tested; the UI (Phase 6) is a
thin layer over this.

Because "generic CSV" by definition has no guaranteed schema, this adapter
is conservative about what it claims: a channel is only marked available
if it was actually mapped AND has non-null data. Time is synthesized from
row order at an assumed sample rate if no time/distance column is mapped
— see `_infer_time_column` — and that's flagged in the lap's notes so
downstream confidence scoring can account for it.
"""

from __future__ import annotations

import re

import pandas as pd

from backend.adapters.base import TelemetryAdapter
from backend.schema.models import (
    DataQuality,
    DataSource,
    Lap,
    Session,
    SessionMetadata,
    TelemetryFrame,
)

# canonical_field -> normalized substrings that commonly indicate that field
# in exported telemetry headers, across tools. Normalization = lowercase,
# strip everything except letters/digits before matching.
COLUMN_ALIASES: dict[str, list[str]] = {
    "t": ["time", "timestamp", "sessiontime", "lapcurrenttime"],
    "distance": ["distance", "lapdist", "lapdistance", "trackdistance"],
    "speed": ["speed", "speedkmh", "speedkph", "groundspeed", "velocity"],
    "rpm": ["rpm", "enginerpm"],
    "gear": ["gear"],
    "throttle": ["throttle", "throttlepos", "accelerator"],
    "brake": ["brake", "brakepos", "brakepressure"],
    "steering_angle": ["steeringwheelangle", "steeringangle", "steer", "swangle"],
    "lat_g": ["lataccel", "latg", "lateralg", "gforcelat", "ay"],
    "long_g": ["lonaccel", "longaccel", "longg", "gforcelon", "ax"],
    "yaw_rate": ["yawrate", "yaw"],
    "gps_x": ["posx", "worldx", "gpsx", "x"],
    "gps_y": ["posy", "worldy", "gpsy", "y"],
    "drs": ["drs"],
    "fuel_flow": ["fuellevel", "fuelflow", "fuelusage"],
}

LAP_COLUMN_ALIASES = ["lap", "lapnumber", "lapnum", "currentlap"]


def _normalize(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


def list_csv_columns(csv_path: str) -> list[str]:
    """What a column-mapping wizard UI would show the user to map from."""
    df = pd.read_csv(csv_path, nrows=0)
    return list(df.columns)


def infer_column_mapping(headers: list[str]) -> dict[str, str]:
    """Best-effort auto-detect canonical_field -> actual CSV header.
    Exact normalized match wins; falls back to substring match. A header
    can only be claimed by one canonical field (first match wins by
    canonical-field iteration order, exact matches processed first)."""
    normalized = {h: _normalize(h) for h in headers}
    mapping: dict[str, str] = {}
    claimed: set[str] = set()

    # pass 1: exact normalized match against alias list
    for field, aliases in COLUMN_ALIASES.items():
        for h, norm_h in normalized.items():
            if h in claimed:
                continue
            if norm_h in aliases:
                mapping[field] = h
                claimed.add(h)
                break

    # pass 2: substring match for anything still unmapped
    for field, aliases in COLUMN_ALIASES.items():
        if field in mapping:
            continue
        for h, norm_h in normalized.items():
            if h in claimed:
                continue
            if any(alias in norm_h for alias in aliases):
                mapping[field] = h
                claimed.add(h)
                break

    return mapping


def _infer_lap_column(headers: list[str]) -> str | None:
    normalized = {h: _normalize(h) for h in headers}
    for h, norm_h in normalized.items():
        if norm_h in LAP_COLUMN_ALIASES:
            return h
    return None


class GenericCSVAdapter(TelemetryAdapter):
    source_name = "generic_csv"

    def load(
        self,
        csv_path: str,
        column_mapping: dict[str, str] | None = None,
        lap_column: str | None = None,
        assumed_hz: float = 20.0,
        driver: str | None = None,
        track: str | None = None,
    ) -> Session:
        df = pd.read_csv(csv_path)
        headers = list(df.columns)

        if column_mapping is None:
            column_mapping = infer_column_mapping(headers)
        if lap_column is None:
            lap_column = _infer_lap_column(headers)

        notes_global = []
        has_time = "t" in column_mapping
        has_distance = "distance" in column_mapping
        if not has_time:
            notes_global.append(f"no time column mapped — synthesized at assumed {assumed_hz}Hz, timing confidence is reduced")

        if lap_column and lap_column in df.columns:
            lap_groups = list(df.groupby(lap_column))
        else:
            lap_groups = [(1, df)]

        laps: list[Lap] = []
        for lap_num_raw, lap_df in lap_groups:
            lap_df = lap_df.reset_index(drop=True)
            frame_dicts = []
            for i, row in lap_df.iterrows():
                fd: dict = {}
                for canonical_field, csv_col in column_mapping.items():
                    if csv_col not in row or pd.isna(row[csv_col]):
                        fd[canonical_field] = None
                        continue
                    val = row[csv_col]
                    if canonical_field in ("gear",):
                        fd[canonical_field] = int(val)
                    elif canonical_field == "drs":
                        fd[canonical_field] = bool(val)
                    else:
                        fd[canonical_field] = float(val)

                if not has_time:
                    fd["t"] = i / assumed_hz
                fd.setdefault("t", 0.0)
                frame_dicts.append(fd)

            available, missing = self._infer_available_channels(frame_dicts)
            frames = [TelemetryFrame(**fd) for fd in frame_dicts]

            try:
                lap_number = int(lap_num_raw)
            except (TypeError, ValueError):
                lap_number = len(laps) + 1

            lap_time = None
            if frames:
                lap_time = frames[-1].t - frames[0].t if has_time else None

            laps.append(
                Lap(
                    lap_number=lap_number,
                    lap_time=lap_time,
                    frames=frames,
                    data_quality=DataQuality(
                        sample_rate_hz=assumed_hz if not has_time else None,
                        available_channels=available,
                        missing_channels=missing,
                        notes=list(notes_global),
                    ),
                )
            )

        return Session(
            metadata=SessionMetadata(
                source=DataSource.GENERIC_CSV,
                track=track,
                driver=driver,
                session_type="Imported CSV",
            ),
            laps=laps,
        )
