"""Contract tests: dense retrieval, null reranker, identity transform, prompts."""

from __future__ import annotations

from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.pipelines.index_lifecycle import IndexLifecycle
from pilotrag.prompts.base import DefaultPromptBuilder
from pilotrag.retrieval.dense import DenseRetriever, DenseRetrieverSettings
from pilotrag.retrieval.query_rewriter import IdentityQueryTransformer
from pilotrag.retrieval.rerankers.none import NullReranker
from pilotrag.testing.contracts import (
    ChatModelContract,
    EmbeddingModelContract,
    PromptBuilderContract,
    QueryTransformerContract,
    RerankerContract,
    RetrieverContract,
)
from pilotrag.testing.fakes import (
    FakeChatModel,
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)


class TestFakeEmbedderContract(EmbeddingModelContract):
    """Re-run the embedding contract for the 32-dimension fake used below."""

    def make_embedder(self) -> FakeEmbeddingModel:
        """Return the fake embedder."""
        return FakeEmbeddingModel(dimension=32)


class TestDenseRetrieverContract(RetrieverContract):
    """Run the shared retriever contract against the dense retriever."""

    def make_store_factory(self) -> InMemoryVectorStoreFactory:
        """Return the in-memory store factory."""
        return InMemoryVectorStoreFactory()

    def make_embeddings(self) -> FakeEmbeddingModel:
        """Return the fake embedder."""
        return FakeEmbeddingModel(dimension=32)

    def make_retriever(
        self,
        embeddings: EmbeddingModel,
        lifecycle: IndexLifecycle,
    ) -> DenseRetriever:
        """Return the dense retriever wired to the contract dependencies."""
        return DenseRetriever(
            DenseRetrieverSettings(top_k=3),
            embeddings,
            lifecycle,
        )


class TestNullRerankerContract(RerankerContract):
    """Run the shared reranker contract against the null reranker."""

    def make_reranker(self) -> NullReranker:
        """Return the null reranker."""
        return NullReranker()


class TestIdentityTransformerContract(QueryTransformerContract):
    """Run the shared transformer contract against the identity transform."""

    def make_transformer(self) -> IdentityQueryTransformer:
        """Return the identity transformer."""
        return IdentityQueryTransformer()


class TestDefaultPromptBuilderContract(PromptBuilderContract):
    """Run the shared prompt contract against the default builder."""

    def make_prompt_builder(self) -> DefaultPromptBuilder:
        """Return the default prompt builder."""
        return DefaultPromptBuilder()


class TestFakeChatModelContract(ChatModelContract):
    """Run the shared chat contract against the fake chat model."""

    def make_chat(self) -> FakeChatModel:
        """Return the fake chat model."""
        return FakeChatModel()
