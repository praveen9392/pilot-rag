"""No-op reranker used until a reranking strategy is enabled."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from pilotrag.core.types import Query, RetrievedChunk


class NullRerankerSettings(BaseModel):
    """Settings for the no-op reranking strategy."""

    model_config = ConfigDict(extra="forbid")

    strategy: Literal["none"] = "none"


class NullReranker:
    """Passes candidates through unchanged, truncated to ``top_n``."""

    name = "none"

    def rerank(
        self,
        query: Query,
        candidates: Sequence[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]:
        """Return the first ``top_n`` candidates with ranks normalized."""
        return [
            candidate.model_copy(update={"rank": position + 1})
            for position, candidate in enumerate(list(candidates)[:top_n])
        ]
