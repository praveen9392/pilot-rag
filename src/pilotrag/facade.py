"""Public facade: the RAG object users interact with."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pilotrag.bootstrap import build_engine
from pilotrag.core.config import PilotRAGSettings
from pilotrag.core.config_loader import config_from_mapping, load_config
from pilotrag.core.types import Answer, IngestionReport, MetadataFilter
from pilotrag.pipelines.health import HealthReport
from pilotrag.pipelines.rag import Engine


class RAG:
    """High-level entry point: configure once, ingest, query, close."""

    def __init__(self, engine: Engine) -> None:
        """Wrap a fully wired engine (prefer the ``from_*`` constructors)."""
        self._engine = engine

    @classmethod
    def from_config(
        cls,
        path: str | Path,
        *,
        overrides: Mapping[str, Any] | None = None,
        overrides_components: Mapping[str, Any] | None = None,
    ) -> RAG:
        """Build a RAG from a YAML config file.

        Args:
            path: Path to the YAML configuration file.
            overrides: Optional raw config overrides (deep-merged over the file).
            overrides_components: Optional ready-made port instances for testing
                or custom integrations.

        Returns:
            A configured RAG instance.

        Raises:
            ConfigurationError: If the config is missing or invalid.
            MissingExtraError: If a provider's dependencies are not installed.
        """
        settings = load_config(path, overrides=dict(overrides or {}))
        return cls(build_engine(settings, overrides_components=overrides_components))

    @classmethod
    def from_mapping(
        cls,
        mapping: Mapping[str, Any],
        *,
        overrides_components: Mapping[str, Any] | None = None,
    ) -> RAG:
        """Build a RAG from a raw configuration mapping (no YAML file needed).

        Raises:
            ConfigurationError: If the mapping fails validation.
        """
        settings = config_from_mapping(dict(mapping))
        return cls(build_engine(settings, overrides_components=overrides_components))

    @classmethod
    def from_settings(
        cls,
        settings: PilotRAGSettings,
        *,
        overrides_components: Mapping[str, Any] | None = None,
    ) -> RAG:
        """Build a RAG from already-validated settings."""
        return cls(build_engine(settings, overrides_components=overrides_components))

    def ingest(
        self,
        *,
        dry_run: bool = False,
        progress: Any | None = None,
    ) -> IngestionReport:
        """Run one explicit ingestion and return its report.

        Raises:
            NoDocumentsFoundError: If the source contains no supported files.
            IngestionError: If reading fails in ``fail`` mode or staging fails.
            IndexLockedError: If another run holds the ingestion lock.
        """
        return self._engine.ingest(dry_run=dry_run, progress=progress)

    def query(
        self,
        question: str,
        *,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
    ) -> Answer:
        """Answer ``question`` from the active index.

        This method is synchronous and may block on provider calls.

        Raises:
            InvalidQueryError: If the question is empty or too long.
            IndexNotFoundError: If no index has been ingested.
            IndexIncompatibleError: If the index fingerprint differs.
            ProviderError: If embedding or generation fails after retries.
        """
        return self._engine.query(question, top_k=top_k, filters=filters)

    async def aquery(
        self,
        question: str,
        *,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
    ) -> Answer:
        """Async twin of ``query``; safe to call from async applications.

        The synchronous pipeline runs on a worker thread, so async event loops
        are not blocked.
        """
        return await self._engine.aquery(question, top_k=top_k, filters=filters)

    def validate(self, *, probe_providers: bool = False) -> HealthReport:
        """Validate configuration, source and index state without side effects.

        Raises:
            ConfigurationError: If the configuration itself is invalid.
        """
        return self._engine.validate(probe_providers=probe_providers)

    def close(self) -> None:
        """Release provider and store resources; safe to call more than once."""
        self._engine.close()

    def __enter__(self) -> RAG:
        """Return self for context-manager usage."""
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        """Release resources on exit."""
        self.close()
