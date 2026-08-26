"""
Canonical telemetry schema.

Every data source (FastF1, sim racing exports, generic CSV) is normalized
into these shapes by its adapter. Downstream modules only ever see this
schema — they never know or care where the data came from.

Fields on TelemetryFrame are Optional because different sources give us
different channels (a generic CSV might only have speed/throttle/brake,
while FastF1 gives us almost everything). Modules must declare which
fields they require and degrade confidence gracefully when data is missing.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class DataSource(str, Enum):
    FASTF1 = "fastf1"
    SIM_RACING = "sim_racing"
    GENERIC_CSV = "generic_csv"


class TelemetryFrame(BaseModel):
    """A single sample of telemetry at one point in time / distance."""

    t: float = Field(..., description="Time in seconds, relative to lap start")
    distance: Optional[float] = Field(None, description="Distance along lap, meters")

    speed: Optional[float] = Field(None, description="km/h")
    rpm: Optional[float] = None
    gear: Optional[int] = None
    throttle: Optional[float] = Field(None, description="0-100 %")
    brake: Optional[float] = Field(None, description="0-100 % or bool as 0/100")
    steering_angle: Optional[float] = Field(None, description="degrees, +right/-left")

    lat_g: Optional[float] = Field(None, description="lateral acceleration, g")
    long_g: Optional[float] = Field(None, description="longitudinal acceleration, g")
    yaw_rate: Optional[float] = Field(None, description="deg/s")

    gps_x: Optional[float] = None
    gps_y: Optional[float] = None

    # Optional / high-end-source-only channels
    tyre_temp_fl: Optional[float] = None
    tyre_temp_fr: Optional[float] = None
    tyre_temp_rl: Optional[float] = None
    tyre_temp_rr: Optional[float] = None
    tyre_press_fl: Optional[float] = None
    tyre_press_fr: Optional[float] = None
    tyre_press_rl: Optional[float] = None
    tyre_press_rr: Optional[float] = None
    damper_fl: Optional[float] = None
    damper_fr: Optional[float] = None
    damper_rl: Optional[float] = None
    damper_rr: Optional[float] = None
    drs: Optional[bool] = None
    fuel_flow: Optional[float] = None


class DataQuality(BaseModel):
    """Describes how much we can trust a lap's data — feeds confidence scoring
    in every downstream module."""

    sample_rate_hz: Optional[float] = None
    available_channels: list[str] = Field(default_factory=list)
    missing_channels: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @property
    def completeness_score(self) -> float:
        """Rough 0-1 score: fraction of 'core' channels present."""
        core = {
            "speed", "throttle", "brake", "steering_angle",
            "gps_x", "gps_y", "lat_g", "long_g",
        }
        present = core.intersection(self.available_channels)
        return len(present) / len(core) if core else 0.0


class Lap(BaseModel):
    lap_number: int
    lap_time: Optional[float] = Field(None, description="seconds")
    is_valid: bool = True
    frames: list[TelemetryFrame] = Field(default_factory=list)
    data_quality: DataQuality = Field(default_factory=DataQuality)


class SessionMetadata(BaseModel):
    source: DataSource
    track: Optional[str] = None
    driver: Optional[str] = None
    session_type: Optional[str] = Field(None, description="FP1/FP2/FP3/Q/Race/Practice/etc")
    date: Optional[str] = None
    car_class: Optional[str] = None


class Session(BaseModel):
    metadata: SessionMetadata
    laps: list[Lap] = Field(default_factory=list)
