"""Contract tests: embedding implementations satisfy the embedding port."""

from __future__ import annotations

import hashlib
import sys
import types
from collections.abc import Sequence
from typing import Any

import pytest

from pilotrag.embeddings.providers.huggingface import (
    HuggingFaceEmbeddingModel,
    HuggingFaceEmbeddingsSettings,
)
from pilotrag.testing.contracts import EmbeddingModelContract
from pilotrag.testing.fakes import FakeEmbeddingModel


class _ContractSentenceTransformer:
    """Minimal deterministic stand-in for ``sentence_transformers.SentenceTransformer``."""

    def __init__(self, model_name_or_path: str, **kwargs: Any) -> None:
        """Accept the adapter's constructor arguments."""
        self.device = kwargs.get("device") or "cpu"

    def get_sentence_embedding_dimension(self) -> int:
        """Return the fixed fake dimension."""
        return 16

    def encode(self, sentences: Sequence[str], **kwargs: Any) -> list[list[float]]:
        """Return a deterministic non-zero vector per sentence."""
        return [
            [(byte + 1) / 256.0 for byte in hashlib.sha256(text.encode("utf-8")).digest()[:16]]
            for text in sentences
        ]


class TestFakeEmbeddingModelContract(EmbeddingModelContract):
    """Run the shared embedding contract against the deterministic fake."""

    def make_embedder(self) -> FakeEmbeddingModel:
        """Return the fake embedder."""
        return FakeEmbeddingModel(dimension=64)


class TestHuggingFaceEmbeddingModelContract(EmbeddingModelContract):
    """Run the shared embedding contract against the Hugging Face adapter.

    A fake ``sentence_transformers`` module stands in for the real library so
    the contract runs offline without the ``huggingface`` extra.
    """

    @pytest.fixture(autouse=True)
    def _fake_sentence_transformers(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Inject the fake sentence-transformers module for every contract test."""
        module = types.ModuleType("sentence_transformers")
        module.SentenceTransformer = _ContractSentenceTransformer  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "sentence_transformers", module)

    def make_embedder(self) -> HuggingFaceEmbeddingModel:
        """Return the Hugging Face adapter with default settings."""
        return HuggingFaceEmbeddingModel(HuggingFaceEmbeddingsSettings())
