"""Unit tests for the local directory source and its path policy."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from pilotrag.core.config import DocumentsSettings
from pilotrag.core.exceptions import ConfigurationError
from pilotrag.ingestion.sources.providers.local_directory import LocalDirectorySource


def make_source(corpus_dir: Path, **overrides: object) -> LocalDirectorySource:
    """Build a source with test-friendly defaults."""
    options: dict[str, object] = {
        "path": str(corpus_dir),
        "max_file_size_mb": 0.001,
    }
    options.update(overrides)
    return LocalDirectorySource(
        DocumentsSettings(**options),  # type: ignore[arg-type]
    )


class TestLocalDirectorySource:
    def test_discovers_markdown_files_sorted(self, corpus_dir: Path) -> None:
        refs = make_source(corpus_dir, max_file_size_mb=5.0).discover()
        names = [ref.relative_path for ref in refs]
        assert names == sorted(names)
        assert "api.md" in names

    def test_extension_filter(self, corpus_dir: Path) -> None:
        (corpus_dir / "notes.txt").write_text("text", encoding="utf-8")
        refs = make_source(corpus_dir, max_file_size_mb=5.0).discover()
        assert all(ref.relative_path.endswith(".md") for ref in refs)

    def test_hidden_files_are_skipped_by_default(self, corpus_dir: Path) -> None:
        (corpus_dir / ".hidden.md").write_text("x", encoding="utf-8")
        refs = make_source(corpus_dir, max_file_size_mb=5.0).discover()
        assert all(not ref.relative_path.startswith(".") for ref in refs)

    def test_hidden_files_included_when_configured(self, corpus_dir: Path) -> None:
        (corpus_dir / ".hidden.md").write_text("x", encoding="utf-8")
        refs = make_source(corpus_dir, max_file_size_mb=5.0, include_hidden=True).discover()
        assert any(ref.relative_path == ".hidden.md" for ref in refs)

    def test_oversized_files_are_skipped(self, corpus_dir: Path) -> None:
        (corpus_dir / "big.md").write_text("x" * 4096, encoding="utf-8")
        refs = make_source(corpus_dir).discover()
        assert all(ref.relative_path != "big.md" for ref in refs)
        assert refs, "files under the size limit must still be discovered"

    def test_symlink_escape_is_skipped(self, corpus_dir: Path, tmp_path: Path) -> None:
        outside = tmp_path / "outside.md"
        outside.write_text("secret", encoding="utf-8")
        try:
            os.symlink(outside, corpus_dir / "linked.md")
        except OSError:
            pytest.skip("symlink creation not permitted on this system")
        refs = make_source(corpus_dir, max_file_size_mb=5.0).discover()
        assert all(ref.relative_path != "linked.md" for ref in refs)

    def test_missing_directory_raises(self, tmp_path: Path) -> None:
        source = LocalDirectorySource(
            DocumentsSettings(path=str(tmp_path / "nope")),
        )
        with pytest.raises(ConfigurationError, match="not a directory"):
            source.discover()
