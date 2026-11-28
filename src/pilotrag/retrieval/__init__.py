"""Built-in retrieval and query-rewrite strategy registrations (lazy import paths)."""

from __future__ import annotations

from pilotrag.core.registry import REGISTRIES, ProviderSpec
from pilotrag.interfaces.query_rewriter import QueryTransformer
from pilotrag.interfaces.retriever import Retriever

RETRIEVER_SPEC: ProviderSpec[Retriever] = ProviderSpec(
    kind="retrievers",
    name="dense",
    factory_path="pilotrag.retrieval.factory:create_retriever",
    config_model_path="pilotrag.retrieval.dense:DenseRetrieverSettings",
)

TRANSFORMER_SPEC: ProviderSpec[QueryTransformer] = ProviderSpec(
    kind="query_rewriters",
    name="identity",
    factory_path="pilotrag.retrieval.factory:create_transformer",
    config_model_path="pilotrag.retrieval.query_rewriter:IdentitySettings",
)


def register() -> None:
    """Register the built-in retrieval and query-rewrite strategies."""
    REGISTRIES.get("retrievers").register(RETRIEVER_SPEC)
    REGISTRIES.get("query_rewriters").register(TRANSFORMER_SPEC)
