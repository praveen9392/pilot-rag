"""Progress reporting port used by the ingestion service."""

from __future__ import annotations

from typing import Protocol

from pilotrag.core.types import JSONValue


class ProgressReporter(Protocol):
    """Receives progress events during long-running ingestion."""

    def on_event(self, event: str, **fields: JSONValue) -> None:
        """Handle one progress event such as ``file_done`` or ``embedding``."""
        ...
