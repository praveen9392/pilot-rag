"""Port for prompt construction."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from pilotrag.core.types import Message, RetrievedChunk


class PromptBuilder(Protocol):
    """Builds the message sequence for one grounded question."""

    def build(
        self,
        question: str,
        contexts: Sequence[RetrievedChunk],
    ) -> list[Message]:
        """Return the messages presenting ``contexts`` for ``question``."""
        ...
