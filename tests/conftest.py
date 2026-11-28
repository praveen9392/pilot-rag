"""Shared fixtures: deterministic corpus, fake-provider settings and RAG instances."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from pilotrag.core.config import (
    DocumentsSettings,
    GenerationSettings,
    LoggingSettings,
    PilotRAGSettings,
    ProviderSection,
    StrategySection,
)
from pilotrag.facade import RAG
from pilotrag.testing.fakes import (
    FakeChatModel,
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)

CORPUS: dict[str, str] = {
    "authentication.md": (
        "# Authentication\n\n"
        "## API keys\n\n"
        "Users authenticate with API keys. The default key lifetime is 30 days.\n\n"
        "## OAuth\n\n"
        "OAuth 2.0 is supported for web clients only.\n"
    ),
    "database.md": (
        "# Database\n\nThe database runs on PostgreSQL 16. Backups run nightly at 02:00 UTC.\n"
    ),
    "api.md": (
        "# API\n\n"
        "The API base URL is https://api.example.com/v1. "
        "The rate limit is 100 requests per minute.\n"
    ),
}


@pytest.fixture
def corpus_dir(tmp_path: Path) -> Path:
    """Write the deterministic test corpus into tmp_path/docs."""
    docs = tmp_path / "docs"
    docs.mkdir()
    for name, content in CORPUS.items():
        (docs / name).write_text(content, encoding="utf-8")
    return docs


@pytest.fixture
def settings(corpus_dir: Path, tmp_path: Path) -> PilotRAGSettings:
    """Return validated settings wired to fake providers and a temp index."""
    return PilotRAGSettings(
        documents=DocumentsSettings(path=str(corpus_dir)),
        chunking=StrategySection(strategy="recursive_markdown", size=400, overlap=80),
        embeddings=ProviderSection(provider="fake"),
        llm=ProviderSection(provider="fake"),
        vector_store=ProviderSection(
            provider="fake",
            path=str(tmp_path / "index"),
        ),
        retrieval=StrategySection(strategy="dense", top_k=3),
        reranking=StrategySection(strategy="none"),
        generation=GenerationSettings(),
        logging=LoggingSettings(level="WARNING"),
    )


@pytest.fixture
def component_overrides() -> dict[str, Any]:
    """Return fake components injected instead of registry-resolved providers."""
    return {
        "embeddings": FakeEmbeddingModel(dimension=64),
        "chat": FakeChatModel(),
        "store_factory": InMemoryVectorStoreFactory(),
    }


@pytest.fixture
def rag(
    settings: PilotRAGSettings,
    component_overrides: dict[str, Any],
) -> RAG:
    """Return a RAG built with fake providers (no network, no services)."""
    return RAG.from_settings(settings, overrides_components=component_overrides)
