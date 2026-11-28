"""Dense vector retriever over an embedding model and the active index."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from pilotrag.core.types import Query, RetrievedChunk
from pilotrag.interfaces.vector_store import QueryableIndex

if TYPE_CHECKING:
    from pilotrag.interfaces.embeddings import EmbeddingModel


class DenseRetrieverSettings(BaseModel):
    """Settings for the dense retrieval strategy."""

    model_config = ConfigDict(extra="forbid")

    strategy: Literal["dense"] = "dense"
    top_k: int = Field(default=5, ge=1)
    # Scores are cosine similarity (1 - cosine distance), which ranges -1..1.
    min_score: float | None = Field(default=None, ge=-1.0, le=1.0)


class DenseRetriever:
    """Embeds the query and searches the active vector store."""

    name = "dense"

    def __init__(
        self,
        settings: DenseRetrieverSettings,
        embeddings: EmbeddingModel,
        lifecycle: QueryableIndex,
    ) -> None:
        """Store dependencies; the store itself is opened lazily per query."""
        self._settings = settings
        self._embeddings = embeddings
        self._lifecycle = lifecycle

    @property
    def settings(self) -> DenseRetrieverSettings:
        """Return the validated strategy settings."""
        return self._settings

    def retrieve(self, query: Query) -> list[RetrievedChunk]:
        """Embed ``query`` and return the nearest chunks from the active index."""
        vector = self._embeddings.embed_query(query.text)
        store = self._lifecycle.store_for_query()
        top_k = query.top_k if query.top_k is not None else self._settings.top_k
        return store.search(vector, top_k, query.filters)
