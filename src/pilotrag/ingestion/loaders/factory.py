"""Factory for document loaders, resolved through the registry."""

from __future__ import annotations

from pilotrag.ingestion.loaders.providers.markdown import MarkdownLoader


def create_loader(settings: object = None, context: object = None) -> MarkdownLoader:
    """Create the Markdown loader (optionless)."""
    return MarkdownLoader()
