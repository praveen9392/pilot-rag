"""Unit and property tests for the recursive Markdown chunker."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import TypeVar

import hypothesis.strategies as st
import pytest
from hypothesis import given, settings
from pydantic import ValidationError

from pilotrag.core.exceptions import ConfigurationError
from pilotrag.core.types import ChunkRecord, JSONValue, SourceDocument
from pilotrag.ingestion.chunking.recursive_markdown import (
    RecursiveMarkdownChunker,
    RecursiveMarkdownSettings,
    _hard_split,
)

T = TypeVar("T")
_GUARD_TIMEOUT_S = 10.0


def run_with_timeout(func: Callable[[], T], timeout_s: float = _GUARD_TIMEOUT_S) -> T:
    """Run ``func`` on a daemon thread and fail (instead of hanging) on timeout."""
    result: list[T] = []
    errors: list[BaseException] = []

    def target() -> None:
        try:
            result.append(func())
        except BaseException as exc:  # pragma: no cover - re-raised below
            errors.append(exc)

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout_s)
    if worker.is_alive():
        pytest.fail(f"did not terminate within {timeout_s}s (infinite loop?)")
    if errors:
        raise errors[0]
    return result[0]


def make_document(text: str, metadata: dict[str, JSONValue] | None = None) -> SourceDocument:
    """Build a minimal source document for chunking tests."""
    return SourceDocument(
        id="doc123",
        uri="file:///doc.md",
        relative_path="doc.md",
        text=text,
        media_type="text/markdown",
        content_hash="hash",
        metadata=metadata or {},
    )


class TestSettings:
    def test_overlap_must_be_smaller_than_size(self) -> None:
        with pytest.raises(ConfigurationError, match="overlap"):
            RecursiveMarkdownSettings(size=200, overlap=200)

    def test_minimum_size_is_enforced(self) -> None:
        with pytest.raises(ValidationError):
            RecursiveMarkdownSettings(size=50)


class TestChunker:
    def test_chunks_are_deterministic(self) -> None:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=200, overlap=40))
        doc = make_document("# H1\n\n" + "word " * 100)
        first = chunker.chunk(doc)
        second = chunker.chunk(doc)
        assert [chunk.id for chunk in first] == [chunk.id for chunk in second]

    def test_heading_path_is_tracked(self) -> None:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=200, overlap=40))
        doc = make_document("# Auth\n\n## Keys\n\nUse API keys.\n")
        chunks = chunker.chunk(doc)
        assert any(chunk.metadata.get("heading_path") == "Auth > Keys" for chunk in chunks)

    def test_offsets_cover_the_text(self) -> None:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=200, overlap=40))
        text = "# T\n\n" + "sentence one. " * 30
        doc = make_document(text)
        chunks = chunker.chunk(doc)
        assert all(chunk.start_offset >= 0 for chunk in chunks)
        assert all(chunk.end_offset <= len(text) for chunk in chunks)
        assert chunks[-1].end_offset == len(text)
        joined = "".join(chunk.text for chunk in chunks)
        assert "sentence one." in joined

    @settings(max_examples=25, deadline=None)
    @given(text=st.text(min_size=1, max_size=2000, alphabet="ab #\n.~`"))
    def test_property_no_chunk_exceeds_size(self, text: str) -> None:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=300, overlap=50))
        chunks = chunker.chunk(make_document(text))
        for chunk in chunks:
            assert len(chunk.text) <= 300 + 60  # hard-split line tolerance


class TestHardSplitRegression:
    """Regression: an early newline inside an oversized piece looped forever."""

    def test_early_newline_with_overlap_terminates(self) -> None:
        text = "x" * 10 + "\n" + "y" * 3000
        spans = run_with_timeout(lambda: _hard_split(text, 0, len(text), 1000, 200))
        assert spans[0] == (0, 11)
        assert all(0 <= start < end <= len(text) for start, end in spans)
        starts = [start for start, _ in spans]
        assert starts == sorted(set(starts)), "every step must make forward progress"
        assert spans[-1][1] == len(text)

    def test_chunker_on_repro_document_terminates_and_covers(self) -> None:
        text = "x" * 10 + "\n" + "y" * 3000
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=1000, overlap=200))
        chunks = run_with_timeout(lambda: chunker.chunk(make_document(text)))
        assert_chunk_invariants(text, chunks, size=1000)

    def test_spans_respect_nonzero_section_start(self) -> None:
        start = len("prefix\n")
        text = "prefix\n" + "a" * 5 + "\n" + "b" * 400
        spans = run_with_timeout(lambda: _hard_split(text, start, len(text), 100, 40))
        assert all(start <= s < e <= len(text) for s, e in spans)
        covered: set[int] = set()
        for span_start, span_end in spans:
            covered.update(range(span_start, span_end))
        assert covered == set(range(start, len(text)))


def assert_chunk_invariants(text: str, chunks: list[ChunkRecord], size: int) -> None:
    """Offsets in bounds, text matches offsets, non-empty, every visible char covered."""
    covered: set[int] = set()
    for chunk in chunks:
        assert 0 <= chunk.start_offset < chunk.end_offset <= len(text)
        assert text[chunk.start_offset : chunk.end_offset] == chunk.text
        assert len(chunk.text) <= size
        covered.update(range(chunk.start_offset, chunk.end_offset))
    visible = {index for index, char in enumerate(text) if not char.isspace()}
    assert visible <= covered, "every non-whitespace character must be in some chunk"


_long_lines = st.lists(
    st.one_of(
        st.text(alphabet="ab #.~`", min_size=0, max_size=80),
        st.integers(min_value=100, max_value=1500).map(lambda n: "z" * n),
    ),
    min_size=1,
    max_size=12,
).map("\n".join)


class TestChunkerProperties:
    @settings(max_examples=60, deadline=None)
    @given(
        text=st.one_of(st.text(min_size=1, max_size=3000, alphabet="ab #\n.~`"), _long_lines),
        size=st.integers(min_value=100, max_value=600),
        overlap_ratio=st.floats(min_value=0.0, max_value=0.9),
    )
    def test_property_terminates_with_valid_covering_spans(
        self,
        text: str,
        size: int,
        overlap_ratio: float,
    ) -> None:
        overlap = min(int(size * overlap_ratio), size - 1)
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=size, overlap=overlap))
        chunks = run_with_timeout(lambda: chunker.chunk(make_document(text)))
        assert_chunk_invariants(text, chunks, size=size)


class TestFrontmatterMetadataPropagation:
    def test_scalar_document_metadata_reaches_every_chunk(self) -> None:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=100, overlap=10))
        doc = make_document(
            "# A\n\n" + "alpha beta gamma. " * 20,
            metadata={
                "title": "A",
                "team": "platform",
                "priority": 2,
                "draft": False,
                "score": 0.5,
                "owner": None,
            },
        )
        chunks = chunker.chunk(doc)
        assert len(chunks) > 1
        for chunk in chunks:
            assert chunk.metadata["team"] == "platform"
            assert chunk.metadata["priority"] == 2
            assert chunk.metadata["draft"] is False
            assert chunk.metadata["score"] == 0.5
            assert chunk.metadata["title"] == "A"
            assert "owner" not in chunk.metadata

    def test_chunker_heading_path_wins_over_frontmatter_key(self) -> None:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=200, overlap=20))
        doc = make_document("# Real\n\nbody text\n", metadata={"heading_path": "bogus"})
        chunks = chunker.chunk(doc)
        assert [chunk.metadata["heading_path"] for chunk in chunks] == ["Real"]

    def test_chunk_ids_do_not_depend_on_metadata(self) -> None:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=200, overlap=20))
        text = "# T\n\n" + "word " * 100
        plain = chunker.chunk(make_document(text))
        tagged = chunker.chunk(make_document(text, metadata={"team": "platform"}))
        assert [chunk.id for chunk in plain] == [chunk.id for chunk in tagged]


class TestHeadingsInsideCodeFences:
    """A ``#`` line inside a fenced code block is code, not a heading (regression).

    Shell snippets routinely contain ``# comment`` lines; treating them as
    headings produced wrong ``heading_path`` values (shown to users as sources)
    and split the code block across chunks.
    """

    FENCED = (
        "# Setup\n\n"
        "Run these steps:\n\n"
        "```bash\n"
        "# install deps\n"
        "pip install pilotrag\n"
        "\n"
        "# run it\n"
        "pilotrag ingest\n"
        "```\n\n"
        "## Next\n\n"
        "Done.\n"
    )

    def chunk(self, text: str, size: int = 500) -> list[ChunkRecord]:
        chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=size, overlap=0))
        return chunker.chunk(make_document(text))

    def test_comment_lines_in_a_fence_do_not_create_headings(self) -> None:
        paths = {str(c.metadata["heading_path"]) for c in self.chunk(self.FENCED)}
        assert paths == {"Setup", "Setup > Next"}

    def test_fence_stays_in_one_chunk_when_it_fits(self) -> None:
        fence_chunks = [c for c in self.chunk(self.FENCED) if "pip install" in c.text]
        assert len(fence_chunks) == 1
        assert "pilotrag ingest\n```" in fence_chunks[0].text

    def test_tilde_fences_are_respected_too(self) -> None:
        text = "# A\n\n~~~\n# not a heading\n~~~\n\n## B\n\nText.\n"
        paths = {str(c.metadata["heading_path"]) for c in self.chunk(text)}
        assert paths == {"A", "A > B"}

    def test_headings_after_a_closed_fence_still_work(self) -> None:
        paths = [str(c.metadata["heading_path"]) for c in self.chunk(self.FENCED)]
        assert paths[-1] == "Setup > Next"

    def test_unclosed_fence_swallows_the_rest_like_commonmark(self) -> None:
        text = "# A\n\n```\n# inside\n\n## also inside\n"
        paths = {str(c.metadata["heading_path"]) for c in self.chunk(text)}
        assert paths == {"A"}

    def test_a_longer_inner_fence_marker_does_not_close_early(self) -> None:
        text = "# A\n\n~~~\n```\n# still code\n```\n~~~\n\n## B\n\nText.\n"
        paths = {str(c.metadata["heading_path"]) for c in self.chunk(text)}
        assert paths == {"A", "A > B"}
