"""Factory for reranking strategies, resolved through the registry."""

from __future__ import annotations

from pilotrag.retrieval.rerankers.none import NullReranker, NullRerankerSettings


def create_reranker(settings: NullRerankerSettings, context: object = None) -> NullReranker:
    """Create the no-op reranker."""
    return NullReranker()
