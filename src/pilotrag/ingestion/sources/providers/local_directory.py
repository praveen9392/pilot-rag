"""Local directory document source with a strict path security policy."""

from __future__ import annotations

import logging
from pathlib import Path

from pilotrag.core.config import DocumentsSettings
from pilotrag.core.exceptions import ConfigurationError
from pilotrag.core.types import SourceRef

logger = logging.getLogger(__name__)


class LocalDirectorySource:
    """Discovers supported files under one configured root directory."""

    name = "local_directory"

    def __init__(self, settings: DocumentsSettings) -> None:
        """Store settings and resolve the root path eagerly."""
        self._settings = settings
        self._root = Path(settings.path).resolve()

    def discover(self) -> list[SourceRef]:
        """Return sorted source refs matching the configured file policy.

        Raises:
            ConfigurationError: If the root does not exist or is not a directory.
        """
        if not self._root.is_dir():
            raise ConfigurationError(
                f"Documents path does not exist or is not a directory: {self._root}",
                hint="Create the directory or fix 'documents.path' in the config.",
            )
        max_bytes = int(self._settings.max_file_size_mb * 1024 * 1024)
        refs: list[SourceRef] = []
        for candidate in sorted(self._root.rglob("*")):
            ref = self._to_ref(candidate, max_bytes)
            if ref is not None:
                refs.append(ref)
        return refs

    def _to_ref(self, candidate: Path, max_bytes: int) -> SourceRef | None:
        """Apply the file policy to one candidate path."""
        if not candidate.is_file():
            return None
        if not self._is_within_root(candidate):
            logger.warning("Skipping path outside documents root: %s", candidate)
            return None
        if not self._settings.include_hidden and _is_hidden(candidate, self._root):
            return None
        if candidate.is_symlink() and not self._settings.follow_symlinks:
            return None
        if not _has_extension(candidate, self._settings.extensions):
            return None
        size = candidate.stat().st_size
        if size > max_bytes:
            logger.warning(
                "Skipping file over size limit (%s > %s bytes): %s",
                size,
                max_bytes,
                candidate,
            )
            return None
        return SourceRef(
            path=str(candidate),
            relative_path=candidate.relative_to(self._root).as_posix(),
            size_bytes=size,
        )

    def _is_within_root(self, candidate: Path) -> bool:
        """Return True when the resolved candidate stays inside the root."""
        try:
            candidate.resolve().relative_to(self._root)
        except ValueError:
            return False
        return True


def _is_hidden(candidate: Path, root: Path) -> bool:
    """Return True when any path component from root to candidate is hidden."""
    return any(part.startswith(".") for part in candidate.relative_to(root).parts)


def _has_extension(candidate: Path, extensions: list[str]) -> bool:
    """Return True when the candidate's extension matches, case-insensitively."""
    suffix = candidate.suffix.lower()
    return any(suffix == ext.lower() for ext in extensions)
