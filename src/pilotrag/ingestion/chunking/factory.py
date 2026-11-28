"""Factory for chunking strategies, resolved through the registry."""

from __future__ import annotations

from pilotrag.ingestion.chunking.recursive_markdown import (
    RecursiveMarkdownChunker,
    RecursiveMarkdownSettings,
)


def create_chunker(
    settings: RecursiveMarkdownSettings,
    context: object = None,
) -> RecursiveMarkdownChunker:
    """Create the recursive Markdown chunker from validated settings."""
    return RecursiveMarkdownChunker(settings)
