"""Built-in reranking strategy registrations (lazy import paths only)."""

from __future__ import annotations

from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.interfaces.reranker import Reranker

RERANKER_SPEC: ProviderSpec[Reranker] = ProviderSpec(
    kind="rerankers",
    name="none",
    factory_path="pilotrag.retrieval.rerankers.factory:create_reranker",
    config_model_path="pilotrag.retrieval.rerankers.none:NullRerankerSettings",
)


def register() -> None:
    """Register the built-in reranking strategies."""
    REGISTRIES.get("rerankers").register(RERANKER_SPEC)
