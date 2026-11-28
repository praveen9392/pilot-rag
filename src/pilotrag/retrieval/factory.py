"""Factory for retrieval strategies, resolved through the registry."""

from __future__ import annotations

from pilotrag.core.registry import FactoryContext
from pilotrag.retrieval.dense import DenseRetriever, DenseRetrieverSettings
from pilotrag.retrieval.query_rewriter import IdentityQueryTransformer, IdentitySettings


def create_retriever(
    settings: DenseRetrieverSettings,
    context: FactoryContext,
) -> DenseRetriever:
    """Create the dense retriever from settings and the factory context."""
    if context.embeddings is None or context.lifecycle is None:
        raise ValueError("Dense retriever requires embeddings and an index lifecycle.")
    return DenseRetriever(settings, context.embeddings, context.lifecycle)


def create_transformer(
    settings: IdentitySettings,
    context: object = None,
) -> IdentityQueryTransformer:
    """Create the identity transformer."""
    return IdentityQueryTransformer()
