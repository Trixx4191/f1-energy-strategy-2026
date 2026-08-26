"""
FastF1 adapter.

Pulls a real F1 session via the `fastf1` package and normalizes it into
the canonical Session schema. FastF1 gives us speed/throttle/brake/gear/
RPM/DRS/GPS by default; it does NOT give tyre temps/pressures or dampers
(that's team-internal data), so those fields stay None for this source —
which is exactly what the Optional canonical schema is for.

Note: FastF1 fetches data from F1's live timing / Ergast mirrors at
runtime, so this adapter needs outbound network access to those hosts.
It can't be exercised inside a sandboxed environment with a restricted
egress allowlist — test it locally where you have full internet access.
Use `adapters.synthetic.SyntheticAdapter` for pipeline development and
CI in the meantime.
"""

from __future__ import annotations

from backend.adapters.base import TelemetryAdapter
from backend.schema.models import (
    DataQuality,
    DataSource,
    Lap,
    Session,
    SessionMetadata,
    TelemetryFrame,
)


class FastF1Adapter(TelemetryAdapter):
    source_name = "fastf1"

    def __init__(self, cache_dir: str = ".fastf1_cache"):
        self.cache_dir = cache_dir

    def load(self, year: int, gp: str, session_type: str, driver: str) -> Session:
        """
        year: e.g. 2024
        gp: e.g. "Silverstone" or round number
        session_type: "FP1" | "FP2" | "FP3" | "Q" | "R"
        driver: driver code, e.g. "VER"
        """
        import fastf1  # imported lazily so the rest of the app doesn't require it

        fastf1.Cache.enable_cache(self.cache_dir)

        f1_session = fastf1.get_session(year, gp, session_type)
        f1_session.load()

        driver_laps = f1_session.laps.pick_driver(driver)

        laps: list[Lap] = []
        for _, lap_row in driver_laps.iterlaps():
            telemetry = lap_row.get_telemetry()

            frame_dicts = []
            for _, row in telemetry.iterrows():
                fd = {
                    "t": float(row.get("Time").total_seconds()) if row.get("Time") is not None else 0.0,
                    "distance": float(row["Distance"]) if "Distance" in row and row["Distance"] == row["Distance"] else None,
                    "speed": float(row["Speed"]) if "Speed" in row else None,
                    "rpm": float(row["RPM"]) if "RPM" in row else None,
                    "gear": int(row["nGear"]) if "nGear" in row else None,
                    "throttle": float(row["Throttle"]) if "Throttle" in row else None,
                    "brake": 100.0 if row.get("Brake") else 0.0 if "Brake" in row else None,
                    "gps_x": float(row["X"]) if "X" in row else None,
                    "gps_y": float(row["Y"]) if "Y" in row else None,
                    "drs": bool(row["DRS"]) if "DRS" in row else None,
                }
                frame_dicts.append(fd)

            available, missing = self._infer_available_channels(frame_dicts)

            frames = [TelemetryFrame(**fd) for fd in frame_dicts]
            laps.append(
                Lap(
                    lap_number=int(lap_row["LapNumber"]),
                    lap_time=lap_row["LapTime"].total_seconds() if lap_row["LapTime"] is not None else None,
                    is_valid=bool(lap_row.get("IsAccurate", True)),
                    frames=frames,
                    data_quality=DataQuality(
                        available_channels=available,
                        missing_channels=missing,
                        notes=["FastF1 source: no tyre temp/pressure/damper data available"],
                    ),
                )
            )

        return Session(
            metadata=SessionMetadata(
                source=DataSource.FASTF1,
                track=gp,
                driver=driver,
                session_type=session_type,
                date=str(f1_session.date) if hasattr(f1_session, "date") else None,
            ),
            laps=laps,
        )
