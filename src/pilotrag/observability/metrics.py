"""No-op telemetry implementation."""

from __future__ import annotations

from pilotrag.core.types import JSONValue


class NoOpTelemetry:
    """Telemetry implementation that discards all events."""

    def record(self, event: str, **fields: JSONValue) -> None:
        """Discard one instrumentation event."""
        return None
