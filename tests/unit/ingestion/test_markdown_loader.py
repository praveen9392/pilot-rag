"""Unit tests for the Markdown reader."""

from __future__ import annotations

from pathlib import Path

import pytest

from pilotrag.core.exceptions import DocumentReadError
from pilotrag.core.types import SourceRef
from pilotrag.ingestion.loaders.providers.markdown import MarkdownLoader


def make_ref(path: Path, relative: str = "doc.md") -> SourceRef:
    """Build a SourceRef for a file in tmp_path."""
    return SourceRef(path=str(path), relative_path=relative, size_bytes=path.stat().st_size)


class TestMarkdownLoader:
    def setup_method(self) -> None:
        """Create a fresh reader for each test."""
        self.reader = MarkdownLoader()

    def test_reads_body_and_metadata(self, tmp_path: Path) -> None:
        file_path = tmp_path / "doc.md"
        file_path.write_text("# Title\n\nBody text.\n", encoding="utf-8")
        document = self.reader.read(make_ref(file_path))
        assert "Body text." in document.text
        assert document.metadata["title"] == "Title"
        assert document.media_type == "text/markdown"
        assert document.content_hash

    def test_frontmatter_title_wins_over_h1(self, tmp_path: Path) -> None:
        file_path = tmp_path / "doc.md"
        file_path.write_text(
            "---\ntitle: Front Title\n---\n\n# Body Title\n\nText.\n",
            encoding="utf-8",
        )
        document = self.reader.read(make_ref(file_path))
        assert document.metadata["title"] == "Front Title"
        assert "# Body Title" in document.text

    def test_frontmatter_is_stripped_from_body(self, tmp_path: Path) -> None:
        file_path = tmp_path / "doc.md"
        file_path.write_text("---\nkey: value\n---\n\nBody.\n", encoding="utf-8")
        document = self.reader.read(make_ref(file_path))
        assert "---" not in document.text
        assert document.metadata["key"] == "value"

    def test_bom_is_stripped(self, tmp_path: Path) -> None:
        file_path = tmp_path / "doc.md"
        file_path.write_bytes(b"\xef\xbb\xbf# Title\n\nBody.\n")
        document = self.reader.read(make_ref(file_path))
        assert document.text.startswith("# Title")

    def test_invalid_utf8_raises_document_read_error(self, tmp_path: Path) -> None:
        file_path = tmp_path / "doc.md"
        file_path.write_bytes(b"\xff\xfe\xfa")
        with pytest.raises(DocumentReadError, match="UTF-8"):
            self.reader.read(make_ref(file_path))

    def test_unterminated_frontmatter_raises(self, tmp_path: Path) -> None:
        file_path = tmp_path / "doc.md"
        file_path.write_text("---\ntitle: x\n\nBody\n", encoding="utf-8")
        with pytest.raises(DocumentReadError, match="unterminated"):
            self.reader.read(make_ref(file_path))

    def test_empty_file_yields_empty_text(self, tmp_path: Path) -> None:
        file_path = tmp_path / "doc.md"
        file_path.write_text("", encoding="utf-8")
        document = self.reader.read(make_ref(file_path))
        assert document.text == ""
