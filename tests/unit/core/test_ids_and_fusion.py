"""Unit tests for ids, fingerprints and rank fusion."""

from __future__ import annotations

from pilotrag.core.fingerprint import IndexFingerprint
from pilotrag.core.ids import chunk_id, document_id
from pilotrag.core.types import ChunkRecord, RetrievedChunk
from pilotrag.retrieval.fusion import reciprocal_rank_fusion


class TestIds:
    def test_document_id_is_stable(self) -> None:
        assert document_id("docs/a.md") == document_id("docs/a.md")

    def test_document_id_differs_by_path(self) -> None:
        assert document_id("docs/a.md") != document_id("docs/b.md")

    def test_chunk_id_is_deterministic(self) -> None:
        first = chunk_id("doc", 0, "fp", "text")
        second = chunk_id("doc", 0, "fp", "text")
        assert first == second

    def test_chunk_id_varies_with_inputs(self) -> None:
        base = chunk_id("doc", 0, "fp", "text")
        assert chunk_id("doc", 1, "fp", "text") != base
        assert chunk_id("doc", 0, "fp2", "text") != base
        assert chunk_id("doc", 0, "fp", "other") != base


class TestFingerprint:
    def _fingerprint(self, model: str = "m1") -> IndexFingerprint:
        return IndexFingerprint(
            embedding_provider="ollama",
            embedding_model=model,
            embedding_dimension=64,
            chunker_name="recursive_markdown",
            chunker_params={"size": 400},
            reader_names=["markdown"],
        )

    def test_identical_fingerprints_have_no_differences(self) -> None:
        assert self._fingerprint().differences(self._fingerprint()) == []

    def test_model_change_is_detected(self) -> None:
        diffs = self._fingerprint().differences(self._fingerprint(model="m2"))
        assert diffs == ["embedding_model"]


class TestReciprocalRankFusion:
    def _item(self, chunk_id_value: str, rank: int) -> RetrievedChunk:
        chunk = ChunkRecord(
            id=chunk_id_value,
            document_id="doc",
            ordinal=rank,
            text="t",
            relative_path="a.md",
        )
        return RetrievedChunk(chunk=chunk, score=1.0, retriever_name="dense", rank=rank)

    def test_items_in_both_lists_rank_higher(self) -> None:
        a = self._item("x", 1)
        b = self._item("y", 2)
        c = self._item("z", 1)
        merged = reciprocal_rank_fusion([[a, b], [c, a]], top_n=3)
        assert next(item.chunk.id for item in merged) == "x"

    def test_respects_top_n(self) -> None:
        merged = reciprocal_rank_fusion(
            [[self._item("x", 1)], [self._item("y", 1)]],
            top_n=1,
        )
        assert len(merged) == 1
