"""
Sim Racing Adapter (iRacing / ACC style CSV exports).

Sim racing telemetry tools (iRacing's own exporter, MoTeC i2 export from
iRacing, Assetto Corsa Competizione's telemetry export, etc.) commonly
export CSV with channel names close to the ones in SIM_RACING_DEFAULT_MAPPING
below — but NOT identical across tools or versions. This adapter is a thin
wrapper over GenericCSVAdapter with those names as sensible defaults, not
a guarantee.

Practical use: try `load()` with no explicit mapping first. If the result's
DataQuality shows unexpectedly few available_channels, your export's
headers differ from the defaults — call
`generic_csv_adapter.list_csv_columns()` on your file, look at what's
actually there, and pass an explicit `column_mapping` override. This is
exactly the same fallback path a "my export doesn't match" wizard flow
would use.

Explicit assumption disclosed: these default names were chosen from
commonly documented iRacing/MoTeC/ACC channel naming conventions, not
verified against a live export in this environment (no sim racing account
or real export file was available to test against here). The adapter
logic itself — CSV parsing, lap splitting, mapping application — IS fully
tested, via round-tripping known synthetic data through CSV and back
(see backend/tests/test_generic_csv_adapter.py and
test_sim_racing_adapter.py). What's NOT verified is that these exact
default header strings match a real iRacing/ACC export byte-for-byte;
treat SIM_RACING_DEFAULT_MAPPING as a strong starting guess to confirm
against your actual export, not a certainty.
"""

from __future__ import annotations

from backend.adapters.generic_csv_adapter import GenericCSVAdapter, infer_column_mapping, list_csv_columns
from backend.schema.models import DataSource, Session

SIM_RACING_DEFAULT_MAPPING: dict[str, str] = {
    "t": "SessionTime",
    "distance": "LapDist",
    "speed": "Speed",
    "rpm": "RPM",
    "gear": "Gear",
    "throttle": "Throttle",
    "brake": "Brake",
    "steering_angle": "SteeringWheelAngle",
    "lat_g": "LatAccel",
    "long_g": "LonAccel",
    "yaw_rate": "YawRate",
    "gps_x": "PosX",
    "gps_y": "PosY",
}

LAP_COLUMN_DEFAULT = "Lap"


class SimRacingAdapter(GenericCSVAdapter):
    source_name = "sim_racing"

    def load(
        self,
        csv_path: str,
        column_mapping: dict[str, str] | None = None,
        lap_column: str | None = None,
        assumed_hz: float = 20.0,
        driver: str | None = None,
        track: str | None = None,
    ) -> Session:
        headers = list_csv_columns(csv_path)
        header_set = set(headers)

        if column_mapping is None:
            # start from the documented default, keep only entries that
            # actually exist in this file, then fill any gaps via
            # auto-detection (handles minor naming variants gracefully)
            column_mapping = {
                field: col for field, col in SIM_RACING_DEFAULT_MAPPING.items() if col in header_set
            }
            inferred = infer_column_mapping(headers)
            for field, col in inferred.items():
                column_mapping.setdefault(field, col)

        if lap_column is None:
            lap_column = LAP_COLUMN_DEFAULT if LAP_COLUMN_DEFAULT in header_set else None

        session = super().load(
            csv_path=csv_path,
            column_mapping=column_mapping,
            lap_column=lap_column,
            assumed_hz=assumed_hz,
            driver=driver,
            track=track,
        )
        session.metadata.source = DataSource.SIM_RACING
        session.metadata.session_type = "Sim Session"
        return session
