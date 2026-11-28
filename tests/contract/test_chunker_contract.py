"""Contract tests: the recursive Markdown chunker satisfies the chunker port."""

from __future__ import annotations

import pytest

from pilotrag.core.types import SourceDocument
from pilotrag.ingestion.chunking.recursive_markdown import (
    RecursiveMarkdownChunker,
    RecursiveMarkdownSettings,
)
from pilotrag.testing.contracts import ChunkerContract

DOCUMENT_TEXT = (
    "# Title\n"
    "\n"
    "Introductory paragraph with several words to split.\n"
    "\n"
    "## Section one\n"
    "\n"
    "Content for section one. Sentence number zero.\n"
    "\n"
    "## Section two\n"
    "\n"
    "```python\n"
    "print('fenced code stays atomic')\n"
    "```\n"
    "\n"
    "Closing paragraph with final words.\n"
)


def make_document() -> SourceDocument:
    """Build the contract document."""
    return SourceDocument(
        id="doc-contract",
        uri="file:///contract-doc.md",
        relative_path="contract-doc.md",
        text=DOCUMENT_TEXT,
        media_type="text/markdown",
        content_hash="0" * 64,
        metadata={"title": "Title"},
    )


class TestRecursiveMarkdownChunkerContract(ChunkerContract):
    """Run the shared chunker contract against the built-in chunker."""

    def make_chunker(self) -> RecursiveMarkdownChunker:
        """Return the chunker with small settings to force many chunks."""
        return RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=120, overlap=20))

    def make_document(self) -> SourceDocument:
        """Return the contract document."""
        return make_document()


class TestRecursiveMarkdownChunkerLargeContract(ChunkerContract):
    """Run the shared chunker contract with large settings (few chunks)."""

    def make_chunker(self) -> RecursiveMarkdownChunker:
        """Return the chunker with default-sized settings."""
        return RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=1000, overlap=200))

    def make_document(self) -> SourceDocument:
        """Return the contract document."""
        return make_document()


@pytest.mark.parametrize(
    ("size", "overlap"),
    [(100, 0), (100, 20), (333, 33), (1000, 200)],
)
def test_chunker_respects_size_across_settings(size: int, overlap: int) -> None:
    """No chunk exceeds the configured size for a range of settings."""
    chunker = RecursiveMarkdownChunker(RecursiveMarkdownSettings(size=size, overlap=overlap))
    chunks = chunker.chunk(make_document())
    assert chunks
    assert all(len(chunk.text) <= size for chunk in chunks)
