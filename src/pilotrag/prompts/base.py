"""Default grounded-answer prompt builder with injection-hardened context blocks."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from pilotrag.core.types import Message, RetrievedChunk
from pilotrag.prompts.templates import SNIPPET_MAX_CHARS, SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class DefaultPromptBuilder:
    """Builds a system + user message pair presenting retrieved chunks."""

    def build(
        self,
        question: str,
        contexts: Sequence[RetrievedChunk],
    ) -> list[Message]:
        """Return the grounded messages for ``question`` and ``contexts``."""
        blocks: list[str] = []
        for position, item in enumerate(contexts, start=1):
            heading = item.chunk.metadata.get("heading_path")
            source = item.chunk.relative_path
            if heading:
                source = f"{source}# {heading}"
            text = item.chunk.text
            if len(text) > SNIPPET_MAX_CHARS:
                logger.warning(
                    "Truncated context chunk %s from %d to %d characters in the prompt.",
                    item.chunk.id,
                    len(text),
                    SNIPPET_MAX_CHARS,
                )
                text = text[:SNIPPET_MAX_CHARS]
            blocks.append(f"[S{position}] source: {source}\n{text}")
        context_text = "\n\n".join(blocks) if blocks else "(no context retrieved)"
        user_content = (
            f"{context_text}\n\n---\n\nQuestion: {question}\n\nAnswer using only the context above."
        )
        return [
            Message(role="system", content=SYSTEM_PROMPT),
            Message(role="user", content=user_content),
        ]
