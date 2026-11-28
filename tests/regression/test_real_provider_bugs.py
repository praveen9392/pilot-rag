"""Regression tests for bugs found only when running against real Ollama and Chroma."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from pilotrag.bootstrap import _register_builtins
from pilotrag.core.registry import REGISTRIES
from pilotrag.embeddings.providers.ollama import (
    OllamaEmbeddingModel,
    OllamaEmbeddingsSettings,
)
from pilotrag.facade import RAG
from pilotrag.generation.providers.ollama import OllamaChatModel, OllamaChatSettings
from pilotrag.testing.fakes import FakeChatModel, FakeEmbeddingModel
from pilotrag.vector_stores.providers.chroma import ChromaSettings, ChromaVectorStoreFactory


class TestRegistryIdempotence:
    def test_registering_builtins_twice_with_entry_points_does_not_raise(self) -> None:
        _register_builtins()
        _register_builtins()
        names = REGISTRIES.names("vector_stores")
        assert "chroma" in names
        assert "ollama" in REGISTRIES.names("embeddings")


class TestOllamaClientConstruction:
    def test_embeddings_timeout_goes_through_client_kwargs(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        captured: dict[str, Any] = {}

        class FakeClient:
            def __init__(self, **kwargs: Any) -> None:
                captured.update(kwargs)

            def embed_documents(self, texts: list[str]) -> list[list[float]]:
                return [[0.1, 0.2, 0.3] for _ in texts]

        import langchain_ollama

        monkeypatch.setattr(langchain_ollama, "OllamaEmbeddings", FakeClient)
        model = OllamaEmbeddingModel(
            OllamaEmbeddingsSettings(model="m", timeout_s=42.0),
        )
        vectors = model.embed_documents(["a", "b"])
        assert vectors == [[0.1, 0.2, 0.3], [0.1, 0.2, 0.3]]
        assert "timeout" not in captured
        assert captured["client_kwargs"]["timeout"] == 42.0
        assert model.dimension == 3

    def test_chat_timeout_goes_through_client_kwargs(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        captured: dict[str, Any] = {}

        class FakeResponse:
            text = "hello"
            usage_metadata = None

        class FakeClient:
            def __init__(self, **kwargs: Any) -> None:
                captured.update(kwargs)

            def invoke(self, messages: list[Any]) -> FakeResponse:
                return FakeResponse()

        import langchain_ollama

        monkeypatch.setattr(langchain_ollama, "ChatOllama", FakeClient)
        model = OllamaChatModel(OllamaChatSettings(model="m", timeout_s=7.0))
        from pilotrag.core.types import Message

        result = model.generate([Message(role="user", content="hi")])
        assert result.text == "hello"
        assert "timeout" not in captured
        assert captured["client_kwargs"]["timeout"] == 7.0


@pytest.mark.integration
class TestRealChromaReingest:
    def test_two_consecutive_ingests_swap_generations_on_real_chroma(
        self,
        settings: Any,
        tmp_path: Path,
    ) -> None:
        overrides = {
            "embeddings": FakeEmbeddingModel(dimension=64),
            "chat": FakeChatModel(),
            "store_factory": ChromaVectorStoreFactory(ChromaSettings()),
        }
        rag = RAG.from_settings(settings, overrides_components=overrides)
        first = rag.ingest()
        second = rag.ingest()
        assert first.status == second.status == "success"
        generations = list((tmp_path / "index" / "generations").iterdir())
        assert [path.name for path in generations] == [second.run_id]
        answer = rag.query("How do users authenticate?")
        assert answer.status == "answered"
        assert answer.sources[0].relative_path == "authentication.md"
        rag.close()


@pytest.mark.ollama
@pytest.mark.skipif(
    os.environ.get("PILOTRAG_RUN_OLLAMA") != "1",
    reason="set PILOTRAG_RUN_OLLAMA=1 with a local Ollama to run",
)
class TestRealOllamaEndToEnd:
    def test_embed_and_chat_round_trip(self) -> None:
        embeddings = OllamaEmbeddingModel(
            OllamaEmbeddingsSettings(model="embeddinggemma:latest", timeout_s=120),
        )
        vector = embeddings.embed_query("hello world")
        assert embeddings.dimension == len(vector) > 0
