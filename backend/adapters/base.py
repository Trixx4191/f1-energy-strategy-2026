"""
Adapter interface. Every data source implements this and produces a
canonical Session. This is the seam that makes the whole platform
source-agnostic — everything downstream of `load()` never touches
source-specific code again.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from backend.schema.models import Session


class TelemetryAdapter(ABC):
    """Base class for all telemetry source adapters."""

    source_name: str

    @abstractmethod
    def load(self, *args, **kwargs) -> Session:
        """Load raw data from the source and return a canonical Session."""
        raise NotImplementedError

    @staticmethod
    def _infer_available_channels(frame_dicts: list[dict]) -> tuple[list[str], list[str]]:
        """Given a list of raw per-frame dicts, figure out which canonical
        channels are actually populated (not all-None) vs missing entirely."""
        from backend.schema.models import TelemetryFrame

        all_fields = set(TelemetryFrame.model_fields.keys()) - {"t", "distance"}
        present = set()
        for fd in frame_dicts:
            for field in all_fields:
                if fd.get(field) is not None:
                    present.add(field)
        missing = sorted(all_fields - present)
        return sorted(present), missing
