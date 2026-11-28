"""Contract tests: the built-in Markdown reader satisfies the reader port."""

from __future__ import annotations

from pathlib import Path

from pilotrag.core.types import SourceRef
from pilotrag.ingestion.loaders.providers.markdown import MarkdownLoader
from pilotrag.testing.contracts import DocumentLoaderContract

SAMPLE_MARKDOWN = (
    "---\n"
    "title: Contract Sample\n"
    "---\n"
    "\n"
    "# Heading\n"
    "\n"
    "Body text with enough content to be non-empty.\n"
)


class TestMarkdownLoaderContract(DocumentLoaderContract):
    """Run the shared reader contract against the built-in Markdown reader."""

    def make_reader(self) -> MarkdownLoader:
        """Return the built-in Markdown reader."""
        return MarkdownLoader()

    def make_ref(self, tmp_path: Path) -> SourceRef:
        """Write a sample Markdown file and return its SourceRef."""
        sample = tmp_path / "sample.md"
        sample.write_text(SAMPLE_MARKDOWN, encoding="utf-8")
        return SourceRef(
            path=str(sample),
            relative_path="sample.md",
            size_bytes=sample.stat().st_size,
        )
