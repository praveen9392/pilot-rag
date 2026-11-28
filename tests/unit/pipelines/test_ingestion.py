"""Unit tests for the ingestion service: staging, recovery and failure policy."""

from __future__ import annotations

from pathlib import Path

import pytest

from pilotrag.core.exceptions import IngestionError, NoDocumentsFoundError
from pilotrag.facade import RAG


class TestIngestion:
    def test_ingest_reports_counts_and_persists(
        self,
        rag: RAG,
        tmp_path: Path,
        settings: object,
    ) -> None:
        report = rag.ingest()
        assert report.status == "success"
        assert report.discovered == 3
        assert report.processed == 3
        assert report.chunks_indexed > 0
        index_dir = tmp_path / "index"
        assert (index_dir / "CURRENT").is_file()
        assert (index_dir / "generations").is_dir()

    def test_empty_source_raises_actionable_error(
        self,
        tmp_path: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        empty = tmp_path / "empty-docs"
        empty.mkdir()
        settings.documents.path = str(empty)  # type: ignore[attr-defined]
        rag = RAG.from_settings(settings, overrides_components=component_overrides)
        with pytest.raises(NoDocumentsFoundError, match="No supported documents"):
            rag.ingest()

    def test_dry_run_does_not_create_index(
        self,
        rag: RAG,
        tmp_path: Path,
    ) -> None:
        report = rag.ingest(dry_run=True)
        assert report.dry_run is True
        assert report.chunks_indexed > 0
        assert not (tmp_path / "index" / "CURRENT").exists()

    def test_failed_reingest_keeps_previous_index_queryable(
        self,
        rag: RAG,
        component_overrides: dict,
        settings: object,
    ) -> None:
        first = rag.ingest()
        assert first.status == "success"
        answer_before = rag.query("How do users authenticate?")
        assert answer_before.sources

        broken = dict(component_overrides)
        from pilotrag.testing.fakes import FakeEmbeddingModel

        class FailingEmbedder(FakeEmbeddingModel):
            def embed_documents(self, texts):
                raise IngestionError("provider exploded")

        broken["embeddings"] = FailingEmbedder(dimension=64)
        settings.embeddings = settings.embeddings.model_copy(update={})  # type: ignore
        rag2 = RAG.from_settings(settings, overrides_components=broken)
        with pytest.raises(IngestionError):
            rag2.ingest()
        answer_after = rag.query("How do users authenticate?")
        assert answer_after.sources
        assert answer_after.sources[0].document == answer_before.sources[0].document

    def test_on_error_skip_reports_partial(
        self,
        corpus_dir: Path,
        tmp_path: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (corpus_dir / "broken.md").write_bytes(b"\xff\xfe")
        settings.documents.on_error = "skip"  # type: ignore[attr-defined]
        rag = RAG.from_settings(settings, overrides_components=component_overrides)
        report = rag.ingest()
        assert report.status == "partial"
        assert report.failed[0].error_code == "document_read"

    def test_on_error_fail_aborts_before_embedding(
        self,
        corpus_dir: Path,
        tmp_path: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (corpus_dir / "broken.md").write_bytes(b"\xff\xfe")
        rag = RAG.from_settings(settings, overrides_components=component_overrides)
        with pytest.raises(IngestionError, match=r"broken\.md"):
            rag.ingest()
        assert not (tmp_path / "index" / "CURRENT").exists()


class ExplodingChunker:
    """Chunker that fails for one specific document and delegates otherwise."""

    name = "recursive_markdown"

    def __init__(self, inner: object, bad_path: str) -> None:
        self._inner = inner
        self._bad_path = bad_path

    def chunk(self, doc: object) -> list:
        if doc.relative_path == self._bad_path:  # type: ignore[attr-defined]
            raise ValueError("chunker blew up")
        return self._inner.chunk(doc)  # type: ignore[attr-defined]

    def fingerprint(self) -> dict:
        return self._inner.fingerprint()  # type: ignore[attr-defined]


def _exploding_chunker(bad_path: str) -> ExplodingChunker:
    from pilotrag.ingestion.chunking.recursive_markdown import (
        RecursiveMarkdownChunker,
        RecursiveMarkdownSettings,
    )

    inner = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=400, overlap=80))
    return ExplodingChunker(inner, bad_path)


class TestChunkerFailurePolicy:
    def test_chunker_error_with_skip_is_a_per_file_failure(
        self,
        settings: object,
        component_overrides: dict,
    ) -> None:
        settings.documents.on_error = "skip"  # type: ignore[attr-defined]
        overrides = {**component_overrides, "chunker": _exploding_chunker("api.md")}
        rag = RAG.from_settings(settings, overrides_components=overrides)  # type: ignore[arg-type]

        report = rag.ingest()

        assert report.status == "partial"
        assert report.processed == 2
        assert [(f.relative_path, f.error_code) for f in report.failed] == [
            ("api.md", "chunking_error"),
        ]
        assert "chunker blew up" in report.failed[0].message
        assert rag.query("How do users authenticate?").status == "answered"

    def test_chunker_error_with_fail_raises_listing_the_file(
        self,
        settings: object,
        component_overrides: dict,
        tmp_path: Path,
    ) -> None:
        overrides = {**component_overrides, "chunker": _exploding_chunker("api.md")}
        rag = RAG.from_settings(settings, overrides_components=overrides)  # type: ignore[arg-type]
        with pytest.raises(IngestionError, match=r"api\.md: chunker blew up"):
            rag.ingest()
        assert not (tmp_path / "index" / "CURRENT").exists()


def _markdown_only(overrides: dict) -> dict:
    """Inject only the Markdown loader so other discovered extensions have no loader."""
    from pilotrag.ingestion.loaders.providers.markdown import MarkdownLoader

    return {**overrides, "loaders": [MarkdownLoader()]}


class TestSkippedSemantics:
    def test_files_without_loader_are_skipped_not_failed(
        self,
        corpus_dir: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (corpus_dir / "notes.txt").write_text("plain text notes", encoding="utf-8")
        settings.documents.extensions = [".md", ".txt"]  # type: ignore[attr-defined]
        rag = RAG.from_settings(settings, overrides_components=_markdown_only(component_overrides))  # type: ignore[arg-type]

        report = rag.ingest()

        assert report.status == "success"
        assert report.discovered == 4
        assert report.processed == 3
        assert report.skipped == 1
        assert report.failed == []

    def test_dry_run_reports_skipped_too(
        self,
        corpus_dir: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (corpus_dir / "notes.txt").write_text("plain text notes", encoding="utf-8")
        settings.documents.extensions = [".md", ".txt"]  # type: ignore[attr-defined]
        rag = RAG.from_settings(settings, overrides_components=_markdown_only(component_overrides))  # type: ignore[arg-type]
        report = rag.ingest(dry_run=True)
        assert (report.skipped, report.processed, report.failed) == (1, 3, [])

    def test_only_unsupported_files_raises_no_documents(
        self,
        tmp_path: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        docs = tmp_path / "txt-only"
        docs.mkdir()
        (docs / "notes.txt").write_text("plain text notes", encoding="utf-8")
        settings.documents.path = str(docs)  # type: ignore[attr-defined]
        settings.documents.extensions = [".txt"]  # type: ignore[attr-defined]
        rag = RAG.from_settings(settings, overrides_components=_markdown_only(component_overrides))  # type: ignore[arg-type]
        with pytest.raises(NoDocumentsFoundError, match="loader"):
            rag.ingest()
        assert not (tmp_path / "index" / "CURRENT").exists()

    def test_empty_document_is_still_a_failure(
        self,
        corpus_dir: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (corpus_dir / "empty.md").write_text("   \n", encoding="utf-8")
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        with pytest.raises(IngestionError, match=r"empty\.md"):
            rag.ingest()
