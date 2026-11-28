"""Ports for telemetry and deterministic runtime services."""

from __future__ import annotations

from typing import Protocol

from pilotrag.core.types import JSONValue


class Telemetry(Protocol):
    """Receives timing and event instrumentation."""

    def record(self, event: str, **fields: JSONValue) -> None:
        """Record one instrumentation event."""
        ...


class Clock(Protocol):
    """Supplies time so services can be tested deterministically."""

    def monotonic(self) -> float:
        """Return a monotonic timestamp in seconds."""
        ...


class IdGenerator(Protocol):
    """Supplies unique identifiers so services can be tested deterministically."""

    def new_id(self) -> str:
        """Return a fresh unique identifier."""
        ...
