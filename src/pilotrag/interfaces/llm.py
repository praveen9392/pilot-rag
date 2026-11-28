"""Port for chat models."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from pilotrag.core.types import ChatResult, Message


class ChatModel(Protocol):
    """Generates text from a message sequence."""

    model_id: str

    def generate(
        self,
        messages: Sequence[Message],
        *,
        timeout_s: float | None = None,
    ) -> ChatResult:
        """Run one chat completion over ``messages``."""
        ...
