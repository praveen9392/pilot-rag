"""End-to-end flows with fake providers: persistence, evidence policy, rebuilds.

Every test here runs the full public API (RAG -> ingest -> query) against the
in-memory fake stack, so the default suite needs no network and no services.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pilotrag.core.exceptions import IngestionError
from pilotrag.core.types import MetadataFilter
from pilotrag.facade import RAG
from pilotrag.testing.fakes import FakeEmbeddingModel


class TestPersistenceAcrossInstances:
    def test_ingest_then_new_instance_query_without_reembedding(
        self,
        settings: object,
        component_overrides: dict,
    ) -> None:
        first = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        report = first.ingest()
        assert report.status == "success"
        ingest_embedder = component_overrides["embeddings"]
        assert ingest_embedder.embed_documents_calls > 0
        first.close()

        fresh_overrides = dict(component_overrides)
        fresh_embedder = FakeEmbeddingModel(dimension=64)
        fresh_overrides["embeddings"] = fresh_embedder
        restarted = RAG.from_settings(settings, overrides_components=fresh_overrides)  # type: ignore[arg-type]
        answer = restarted.query("How do users authenticate?")

        assert answer.status == "answered"
        assert answer.sources[0].relative_path == "authentication.md"
        assert fresh_embedder.embed_documents_calls == 0, "query must not re-embed documents"
        assert fresh_embedder.embed_query_calls == 1

    def test_sources_carry_heading_and_snippet(
        self,
        settings: object,
        component_overrides: dict,
    ) -> None:
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        rag.ingest()
        answer = rag.query("How do users authenticate?")
        source = answer.sources[0]
        assert source.relative_path == "authentication.md"
        assert source.chunk_id
        assert source.snippet
        assert source.heading_path


class TestInsufficientEvidence:
    def test_no_relevant_documents_skips_llm_and_reports_status(
        self,
        settings: object,
        component_overrides: dict,
    ) -> None:
        settings.retrieval = settings.retrieval.model_copy(update={"min_score": 0.99})  # type: ignore[attr-defined]
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        rag.ingest()
        chat = component_overrides["chat"]

        answer = rag.query("quantum flux capacitor recalibration xylophone")

        assert answer.status == "insufficient_evidence"
        assert answer.sources == []
        assert chat.calls == [], "the LLM must not be called without evidence"

    def test_custom_insufficient_evidence_message_is_used(
        self,
        settings: object,
        component_overrides: dict,
    ) -> None:
        settings.retrieval = settings.retrieval.model_copy(update={"min_score": 0.99})  # type: ignore[attr-defined]
        settings.generation = settings.generation.model_copy(  # type: ignore[attr-defined]
            update={"insufficient_evidence_message": "No evidence found."},
        )
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        rag.ingest()
        answer = rag.query("quantum flux capacitor recalibration xylophone")
        assert answer.text == "No evidence found."


class TestRebuild:
    def test_rebuild_replaces_index_and_drops_removed_documents(
        self,
        corpus_dir: Path,
        settings: object,
        component_overrides: dict,
        tmp_path: Path,
    ) -> None:
        (corpus_dir / "zebra.md").write_text(
            "# Zebra\n\nThe zebra token is QUINTESSENCE.\n",
            encoding="utf-8",
        )
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        rag.ingest()
        before = rag.query("QUINTESSENCE zebra")
        assert before.status == "answered"
        assert before.sources[0].relative_path == "zebra.md"
        pointer_before = (tmp_path / "index" / "CURRENT").read_text(encoding="utf-8")

        (corpus_dir / "zebra.md").unlink()
        report = rag.ingest()
        assert report.status == "success"
        assert report.processed == 3

        after = rag.query("QUINTESSENCE zebra")
        assert all(source.relative_path != "zebra.md" for source in after.sources)
        assert (tmp_path / "index" / "CURRENT").read_text(encoding="utf-8") != pointer_before
        generations = tmp_path / "index" / "generations"
        assert len(list(generations.iterdir())) == 1, "old generation must be cleaned up"

    def test_failed_rebuild_keeps_old_index_queryable(
        self,
        settings: object,
        component_overrides: dict,
        tmp_path: Path,
    ) -> None:
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        rag.ingest()
        pointer_before = (tmp_path / "index" / "CURRENT").read_text(encoding="utf-8")
        answer_before = rag.query("How do users authenticate?")

        class ExplodingEmbedder(FakeEmbeddingModel):
            def embed_documents(self, texts: object) -> list[list[float]]:
                raise IngestionError("provider exploded mid-run")

        broken = dict(component_overrides)
        broken["embeddings"] = ExplodingEmbedder(dimension=64)
        failing = RAG.from_settings(settings, overrides_components=broken)  # type: ignore[arg-type]
        with pytest.raises(IngestionError):
            failing.ingest()

        assert (tmp_path / "index" / "CURRENT").read_text(encoding="utf-8") == pointer_before
        answer_after = rag.query("How do users authenticate?")
        assert answer_after.status == "answered"
        assert answer_after.sources[0].relative_path == answer_before.sources[0].relative_path


class TestFrontmatterFilters:
    def test_frontmatter_key_filter_restricts_results(
        self,
        corpus_dir: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (corpus_dir / "platform-auth.md").write_text(
            "---\nteam: platform\n---\n# Platform auth\n\n"
            "Users authenticate with short-lived tokens on the platform.\n",
            encoding="utf-8",
        )
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        rag.ingest()

        unfiltered = rag.query("How do users authenticate?")
        assert {s.relative_path for s in unfiltered.sources} > {"platform-auth.md"}

        filtered = rag.query(
            "How do users authenticate?",
            filters=MetadataFilter(equalities={"team": "platform"}),
        )
        assert filtered.status == "answered"
        assert {s.relative_path for s in filtered.sources} == {"platform-auth.md"}

        nothing = rag.query(
            "How do users authenticate?",
            filters=MetadataFilter(equalities={"team": "platform", "title": "API"}),
        )
        assert nothing.status == "insufficient_evidence"
