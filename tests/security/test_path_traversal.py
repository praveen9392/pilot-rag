"""Security: path traversal cannot pull content from outside the documents root."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from pilotrag.core.config import DocumentsSettings
from pilotrag.facade import RAG
from pilotrag.ingestion.sources.providers.local_directory import LocalDirectorySource

OUTSIDE_MARKER = "OUTSIDE-CONTENT-MUST-NOT-BE-INDEXED"


def _symlink_or_skip(link: Path, target: Path) -> None:
    """Create a symlink or skip when the OS refuses (Windows without privileges)."""
    try:
        os.symlink(target, link)
    except OSError as exc:
        pytest.skip(f"symlink creation not permitted on this system: {exc}")


class TestPathTraversal:
    def test_symlink_escape_is_never_discovered_or_indexed(
        self,
        corpus_dir: Path,
        tmp_path: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        outside = tmp_path / "outside.md"
        outside.write_text(f"# Outside\n\n{OUTSIDE_MARKER}\n", encoding="utf-8")
        _symlink_or_skip(corpus_dir / "escape.md", outside)

        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]
        report = rag.ingest()
        assert all(failure.relative_path != "escape.md" for failure in report.failed)
        answer = rag.query(OUTSIDE_MARKER)
        assert all(source.relative_path != "escape.md" for source in answer.sources)

    def test_symlink_escape_is_blocked_even_with_follow_symlinks(
        self,
        corpus_dir: Path,
        tmp_path: Path,
    ) -> None:
        outside = tmp_path / "outside.md"
        outside.write_text(OUTSIDE_MARKER, encoding="utf-8")
        _symlink_or_skip(corpus_dir / "escape.md", outside)
        source = LocalDirectorySource(
            DocumentsSettings(path=str(corpus_dir), follow_symlinks=True),
        )

        refs = source.discover()

        assert all(ref.relative_path != "escape.md" for ref in refs)

    def test_symlink_target_inside_root_is_allowed_when_following(
        self,
        corpus_dir: Path,
        tmp_path: Path,
    ) -> None:
        target = corpus_dir / "real.md"
        target.write_text("# Real\n\nInside content.\n", encoding="utf-8")
        _symlink_or_skip(corpus_dir / "alias.md", target)
        source = LocalDirectorySource(
            DocumentsSettings(path=str(corpus_dir), follow_symlinks=True),
        )

        refs = source.discover()

        assert any(ref.relative_path == "alias.md" for ref in refs)

    def test_dotdot_in_documents_path_is_normalized(
        self,
        corpus_dir: Path,
        tmp_path: Path,
        settings: object,
        component_overrides: dict,
    ) -> None:
        (tmp_path / "sneaky.md").write_text(OUTSIDE_MARKER, encoding="utf-8")
        settings.documents.path = str(corpus_dir / ".." / "docs")  # type: ignore[attr-defined]
        rag = RAG.from_settings(settings, overrides_components=component_overrides)  # type: ignore[arg-type]

        report = rag.ingest()

        assert report.processed == 3, "the '..' path must resolve to the intended docs root"
        answer = rag.query(OUTSIDE_MARKER)
        assert all(source.relative_path != "sneaky.md" for source in answer.sources)
