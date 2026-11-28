"""Integration tests against real local Chroma (marked ``integration``).

These run in the default suite where chromadb is installed; CI without the
``chroma`` extra can deselect them with ``-m "not integration"``.
"""

from __future__ import annotations

import os

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

from pathlib import Path

import pytest
from pydantic import ValidationError

pytest.importorskip("chromadb", reason="chromadb is not installed")

from pilotrag.core.config import (
    DocumentsSettings,
    GenerationSettings,
    LoggingSettings,
    PilotRAGSettings,
    ProviderSection,
    StrategySection,
)
from pilotrag.core.types import ChunkRecord, EmbeddedChunk, MetadataFilter
from pilotrag.facade import RAG
from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.interfaces.vector_store import VectorStoreFactory
from pilotrag.testing.contracts import (
    VectorStoreContract,
    VectorStoreFactoryContract,
)
from pilotrag.testing.fakes import (
    FakeChatModel,
    FakeEmbeddingModel,
    InMemoryVectorStoreFactory,
)
from pilotrag.vector_stores.providers.chroma import (
    ChromaSettings,
    ChromaVectorStoreFactory,
)


@pytest.mark.integration
class TestChromaVectorStoreContract(VectorStoreContract):
    """Run the shared store contract against real Chroma on a temp dir."""

    def make_factory(self) -> VectorStoreFactory:
        """Return the Chroma factory (path is passed per location)."""
        return ChromaVectorStoreFactory(ChromaSettings(path=""))

    def make_embedder(self) -> EmbeddingModel:
        """Return the deterministic fake embedder."""
        return FakeEmbeddingModel(dimension=16)


@pytest.mark.integration
class TestChromaFactoryContract(VectorStoreFactoryContract):
    """Run the shared generation-management contract against real Chroma."""

    def make_factory(self) -> VectorStoreFactory:
        """Return the Chroma factory (path is passed per location)."""
        return ChromaVectorStoreFactory(ChromaSettings(path=""))

    def make_embedder(self) -> EmbeddingModel:
        """Return the deterministic fake embedder."""
        return FakeEmbeddingModel(dimension=16)


@pytest.mark.integration
class TestChromaMetadataFilterRegression:
    """Regression: user metadata keys must match, not only built-in keys."""

    def test_filter_by_user_metadata_key_matches_stored_chunks(
        self,
        tmp_path: Path,
    ) -> None:
        factory = ChromaVectorStoreFactory(ChromaSettings(path=str(tmp_path / "index")))
        store = factory.open(tmp_path / "index" / "gen", create=True)
        store.add(
            [
                EmbeddedChunk(
                    chunk=ChunkRecord(
                        id=f"chunk-{ordinal}",
                        document_id="doc",
                        ordinal=ordinal,
                        text=text,
                        relative_path="doc.md",
                        metadata={"topic": topic},
                    ),
                    vector=[float(ordinal), 1.0, 0.0],
                )
                for ordinal, (text, topic) in enumerate(
                    [("cats purr", "cats"), ("dogs bark", "dogs")],
                )
            ],
        )

        results = store.search(
            [1.0, 1.0, 0.0],
            10,
            MetadataFilter(equalities={"topic": "cats"}),
        )

        assert [item.chunk.id for item in results] == ["chunk-0"]
        assert all(item.chunk.metadata.get("topic") == "cats" for item in results)
        store.close()

    def test_filter_by_relative_path_matches(self, tmp_path: Path) -> None:
        factory = ChromaVectorStoreFactory(ChromaSettings(path=str(tmp_path / "index")))
        store = factory.open(tmp_path / "index" / "gen", create=True)
        store.add(
            [
                EmbeddedChunk(
                    chunk=ChunkRecord(
                        id=f"chunk-{ordinal}",
                        document_id=f"doc-{ordinal}",
                        ordinal=0,
                        text=f"text {ordinal}",
                        relative_path=f"doc-{ordinal}.md",
                    ),
                    vector=[float(ordinal), 1.0, 0.0],
                )
                for ordinal in range(2)
            ],
        )

        results = store.search(
            [0.0, 1.0, 0.0],
            10,
            MetadataFilter(equalities={"relative_path": "doc-1.md"}),
        )

        assert [item.chunk.id for item in results] == ["chunk-1"]
        store.close()


@pytest.mark.integration
class TestChromaPersistAcrossFactoryInstances:
    def test_data_survives_new_factory_and_store_instances(self, tmp_path: Path) -> None:
        base = tmp_path / "index"
        first_factory = ChromaVectorStoreFactory(ChromaSettings(path=str(base)))
        staging = first_factory.create_staging(base, "run-persist")
        staging.add(
            [
                EmbeddedChunk(
                    chunk=ChunkRecord(
                        id="chunk-keep",
                        document_id="doc",
                        ordinal=0,
                        text="the cat sat on the mat",
                        relative_path="doc.md",
                    ),
                    vector=[1.0, 0.5, 0.25],
                ),
            ],
        )
        staging.close()
        first_factory.promote(base, "run-persist")

        second_factory = ChromaVectorStoreFactory(ChromaSettings(path=str(base)))
        reopened = second_factory.open(base / "generations" / "run-persist", create=False)

        assert reopened.count() == 1
        results = reopened.search([1.0, 0.5, 0.25], 1, None)
        assert results[0].chunk.id == "chunk-keep"
        reopened.close()


def _two_key_chunks() -> list[EmbeddedChunk]:
    rows = [("a1", "alpha", "x"), ("a2", "alpha", "y"), ("b1", "beta", "x")]
    return [
        EmbeddedChunk(
            chunk=ChunkRecord(
                id=chunk_id_value,
                document_id=f"doc-{chunk_id_value}",
                ordinal=0,
                text=f"text {chunk_id_value}",
                relative_path=f"{chunk_id_value}.md",
                metadata={"team": team, "tier": tier},
            ),
            vector=[1.0, float(position), 0.5],
        )
        for position, (chunk_id_value, team, tier) in enumerate(rows)
    ]


@pytest.mark.integration
class TestChromaMultiKeyFilterRegression:
    """Regression: several equalities crashed chromadb ('exactly one operator')."""

    def test_two_user_keys_are_combined_with_and(self, tmp_path: Path) -> None:
        factory = ChromaVectorStoreFactory(ChromaSettings(path=str(tmp_path / "index")))
        store = factory.open(tmp_path / "index" / "gen", create=True)
        store.add(_two_key_chunks())

        results = store.search(
            [1.0, 1.0, 0.5],
            10,
            MetadataFilter(equalities={"team": "alpha", "tier": "x"}),
        )

        assert [item.chunk.id for item in results] == ["a1"]
        store.close()

    def test_builtin_and_user_key_combined(self, tmp_path: Path) -> None:
        factory = ChromaVectorStoreFactory(ChromaSettings(path=str(tmp_path / "index")))
        store = factory.open(tmp_path / "index" / "gen", create=True)
        store.add(_two_key_chunks())

        results = store.search(
            [1.0, 1.0, 0.5],
            10,
            MetadataFilter(equalities={"relative_path": "b1.md", "tier": "x"}),
        )

        assert [item.chunk.id for item in results] == ["b1"]
        store.close()

    def test_in_memory_fake_has_same_semantics(self, tmp_path: Path) -> None:
        store = InMemoryVectorStoreFactory().open(tmp_path / "fake", create=True)
        store.add(_two_key_chunks())
        both = MetadataFilter(equalities={"team": "alpha", "tier": "x"})
        mixed = MetadataFilter(equalities={"relative_path": "b1.md", "tier": "x"})
        assert [r.chunk.id for r in store.search([1.0, 1.0, 0.5], 10, both)] == ["a1"]
        assert [r.chunk.id for r in store.search([1.0, 1.0, 0.5], 10, mixed)] == ["b1"]


class TestChromaCollectionNameValidation:
    @pytest.mark.parametrize("name", ["abc", "pilotrag", "team-docs.v2", "A_1", "x" * 512])
    def test_valid_names_are_accepted(self, name: str) -> None:
        assert ChromaSettings(collection=name).collection == name

    @pytest.mark.parametrize(
        "name",
        ["", "ab", "-abc", "abc-", ".abc", "has space", "slash/name", "x" * 513, "ümlaut"],
    )
    def test_invalid_names_are_rejected_with_clear_message(self, name: str) -> None:
        with pytest.raises(ValidationError, match="Chroma collection name"):
            ChromaSettings(collection=name)


def _corpus(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (root / name).write_text(content, encoding="utf-8")
    return root


_CHROMA_CORPUS = {
    "auth.md": "# Auth\n\nUsers authenticate with API keys.\n",
    "platform.md": (
        "---\nteam: platform\n---\n# Platform\n\nUsers authenticate with platform tokens.\n"
    ),
}


def _chroma_rag(tmp_path: Path, name: str) -> RAG:
    settings = PilotRAGSettings(
        documents=DocumentsSettings(path=str(_corpus(tmp_path / f"{name}-docs", _CHROMA_CORPUS))),
        chunking=StrategySection(strategy="recursive_markdown", size=400, overlap=80),
        embeddings=ProviderSection(provider="fake"),
        llm=ProviderSection(provider="fake"),
        vector_store=ProviderSection(provider="fake", path=str(tmp_path / f"{name}-index")),
        retrieval=StrategySection(strategy="dense", top_k=3),
        reranking=StrategySection(strategy="none"),
        generation=GenerationSettings(),
        logging=LoggingSettings(level="WARNING"),
    )
    return RAG.from_settings(
        settings,
        overrides_components={
            "embeddings": FakeEmbeddingModel(dimension=64),
            "chat": FakeChatModel(),
            "store_factory": ChromaVectorStoreFactory(ChromaSettings(path="")),
        },
    )


@pytest.mark.integration
class TestChromaEndToEnd:
    def test_frontmatter_filter_restricts_results(self, tmp_path: Path) -> None:
        rag = _chroma_rag(tmp_path, "fm")
        rag.ingest()

        answer = rag.query(
            "How do users authenticate?",
            filters=MetadataFilter(equalities={"team": "platform"}),
        )

        assert answer.status == "answered"
        assert {source.relative_path for source in answer.sources} == {"platform.md"}
        rag.close()

    def test_reingest_after_query_promotes_and_cleans_up_on_this_os(
        self,
        tmp_path: Path,
    ) -> None:
        rag = _chroma_rag(tmp_path, "re")
        rag.ingest()
        assert rag.query("How do users authenticate?").status == "answered"

        rag.ingest()

        assert rag.query("How do users authenticate?").status == "answered"
        generations = list((tmp_path / "re-index" / "generations").iterdir())
        assert len(generations) == 1, "superseded generation must be removed"
        rag.close()


@pytest.mark.integration
class TestChromaCloseIsolation:
    """Regression: close() cleared chromadb's process-global system cache."""

    def test_closing_one_store_keeps_other_store_usable(self, tmp_path: Path) -> None:
        factory = ChromaVectorStoreFactory(ChromaSettings(path=""))
        first = factory.open(tmp_path / "one", create=True)
        second = factory.open(tmp_path / "two", create=True)
        chunks = _two_key_chunks()
        first.add(chunks)
        second.add(chunks)

        first.close()

        assert second.count() == len(chunks)
        assert second.search([1.0, 1.0, 0.5], 1, None)
        second.close()

    def test_closing_unrelated_store_then_sharing_a_path_keeps_working(
        self,
        tmp_path: Path,
    ) -> None:
        """Old close() wiped the registry, so two clients on one path stopped sharing
        a System and closing one broke the other ('RustBindingsAPI' has no 'bindings')."""
        factory = ChromaVectorStoreFactory(ChromaSettings(path=""))
        unrelated = factory.open(tmp_path / "one", create=True)
        first = factory.open(tmp_path / "two", create=True)
        first.add(_two_key_chunks())

        unrelated.close()
        second = factory.open(tmp_path / "two", create=False)
        first.close()

        assert second.count() == 3
        assert second.search([1.0, 1.0, 0.5], 1, None)
        second.close()

    def test_two_engines_one_ingests_and_closes_other_still_queries(
        self,
        tmp_path: Path,
    ) -> None:
        reader = _chroma_rag(tmp_path, "reader")
        writer = _chroma_rag(tmp_path, "writer")
        reader.ingest()
        writer.ingest()
        assert reader.query("How do users authenticate?").status == "answered"

        writer.ingest()
        writer.close()

        assert reader.query("How do users authenticate?").status == "answered"
        reader.close()
