"""Default runtime service implementations for clock and id generation."""

from __future__ import annotations

import time
import uuid


class SystemClock:
    """Clock backed by time.monotonic."""

    def monotonic(self) -> float:
        """Return a monotonic timestamp in seconds."""
        return time.monotonic()


class SystemIdGenerator:
    """Id generator backed by uuid4."""

    def new_id(self) -> str:
        """Return a fresh unique identifier."""
        return uuid.uuid4().hex
