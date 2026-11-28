"""Contract tests: the in-memory fake store and its factory satisfy the ports."""

from __future__ import annotations

from pathlib import Path

from pilotrag.testing.contracts import (
    VectorStoreContract,
    VectorStoreFactoryContract,
)
from pilotrag.testing.fakes import (
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)


class TestInMemoryVectorStoreContract(VectorStoreContract):
    """Run the shared store contract against the in-memory fake."""

    def make_factory(self) -> InMemoryVectorStoreFactory:
        """Return the in-memory store factory."""
        return InMemoryVectorStoreFactory()

    def make_embedder(self) -> FakeEmbeddingModel:
        """Return the fake embedder used to vectorize contract texts."""
        return FakeEmbeddingModel(dimension=32)


class TestInMemoryVectorStoreFactoryContract(VectorStoreFactoryContract):
    """Run the shared factory contract against the in-memory fake factory."""

    def make_factory(self) -> InMemoryVectorStoreFactory:
        """Return the in-memory store factory."""
        return InMemoryVectorStoreFactory()

    def make_embedder(self) -> FakeEmbeddingModel:
        """Return the fake embedder used to vectorize contract texts."""
        return FakeEmbeddingModel(dimension=32)

    def make_base_location(self, tmp_path: Path) -> Path:
        """Return the base index directory."""
        return tmp_path / "index"
