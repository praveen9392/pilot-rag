"""Unit tests for the query service and index compatibility checks."""

from __future__ import annotations

import pytest

from pilotrag.core.exceptions import (
    IndexIncompatibleError,
    IndexNotFoundError,
    InvalidQueryError,
)
from pilotrag.facade import RAG


class TestQuery:
    def test_query_returns_answer_with_sources(self, rag: RAG) -> None:
        rag.ingest()
        answer = rag.query("How do users authenticate?")
        assert answer.status == "answered"
        assert answer.text
        assert answer.sources
        assert answer.sources[0].relative_path == "authentication.md"
        assert answer.run_id

    def test_query_before_ingest_raises_index_not_found(self, rag: RAG) -> None:
        with pytest.raises(IndexNotFoundError, match="ingest"):
            rag.query("anything")

    def test_fingerprint_mismatch_is_rejected(
        self,
        rag: RAG,
        settings: object,
        component_overrides: dict,
    ) -> None:
        rag.ingest()
        settings.chunking = settings.chunking.model_copy(  # type: ignore[attr-defined]
            update={"size": 900, "overlap": 100},
        )
        rag2 = RAG.from_settings(settings, overrides_components=component_overrides)
        with pytest.raises(IndexIncompatibleError, match="chunker"):
            rag2.query("How do users authenticate?")

    def test_empty_question_is_rejected(self, rag: RAG) -> None:
        rag.ingest()
        with pytest.raises(InvalidQueryError):
            rag.query("   ")

    async def test_aquery_matches_query(self, rag: RAG) -> None:
        rag.ingest()
        sync_answer = rag.query("How do users authenticate?")
        async_answer = await rag.aquery("How do users authenticate?")
        assert async_answer.status == sync_answer.status
        assert async_answer.sources[0].relative_path == sync_answer.sources[0].relative_path

    def test_index_survives_new_engine_instance(
        self,
        rag: RAG,
        settings: object,
        component_overrides: dict,
    ) -> None:
        rag.ingest()
        rag.close()
        rag2 = RAG.from_settings(settings, overrides_components=component_overrides)
        answer = rag2.query("How do users authenticate?")
        assert answer.status == "answered"
        assert answer.sources[0].relative_path == "authentication.md"


class TestMinScoreRange:
    @pytest.mark.parametrize("value", [-1.0, -0.25, 0.0, 1.0])
    def test_cosine_similarity_range_is_accepted(self, value: float) -> None:
        from pilotrag.retrieval.dense import DenseRetrieverSettings

        assert DenseRetrieverSettings(min_score=value).min_score == value

    @pytest.mark.parametrize("value", [-1.01, 1.01])
    def test_out_of_range_is_rejected(self, value: float) -> None:
        from pydantic import ValidationError

        from pilotrag.retrieval.dense import DenseRetrieverSettings

        with pytest.raises(ValidationError):
            DenseRetrieverSettings(min_score=value)


class TestPromptTruncationWarning:
    def _context(self, text: str) -> list:
        from pilotrag.core.types import ChunkRecord, RetrievedChunk

        chunk = ChunkRecord(
            id="chunk-long",
            document_id="doc",
            ordinal=0,
            text=text,
            relative_path="doc.md",
        )
        return [RetrievedChunk(chunk=chunk, score=0.9, retriever_name="dense", rank=1)]

    def test_long_chunk_is_truncated_with_warning_without_content(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        from pilotrag.prompts.base import DefaultPromptBuilder
        from pilotrag.prompts.templates import SNIPPET_MAX_CHARS

        secret_tail = "SECRETTAIL"
        text = "a" * SNIPPET_MAX_CHARS + secret_tail
        with caplog.at_level("WARNING", logger="pilotrag.prompts.base"):
            messages = DefaultPromptBuilder().build("q?", self._context(text))

        assert secret_tail not in messages[-1].content
        records = [r for r in caplog.records if r.name == "pilotrag.prompts.base"]
        assert len(records) == 1
        assert records[0].levelname == "WARNING"
        message = records[0].getMessage()
        assert "chunk-long" in message
        assert str(len(text)) in message
        assert "aaaa" not in message

    def test_short_chunk_logs_nothing(self, caplog: pytest.LogCaptureFixture) -> None:
        from pilotrag.prompts.base import DefaultPromptBuilder

        with caplog.at_level("WARNING", logger="pilotrag.prompts.base"):
            DefaultPromptBuilder().build("q?", self._context("short text"))
        assert not [r for r in caplog.records if r.name == "pilotrag.prompts.base"]
