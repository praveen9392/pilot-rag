"""Factory for document sources, resolved through the registry."""

from __future__ import annotations

from pilotrag.core.config import DocumentsSettings
from pilotrag.ingestion.sources.providers.local_directory import LocalDirectorySource


def create_source(
    settings: DocumentsSettings,
    context: object = None,
) -> LocalDirectorySource:
    """Create the local directory source from its settings."""
    return LocalDirectorySource(settings)
