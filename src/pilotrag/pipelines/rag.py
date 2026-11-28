"""The Engine: composed application services behind one object."""

from __future__ import annotations

import asyncio
import logging

from pilotrag.core.config import DocumentsSettings
from pilotrag.core.fingerprint import IndexFingerprint
from pilotrag.core.types import Answer, IngestionReport, MetadataFilter
from pilotrag.interfaces.document_source import DocumentSource
from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.interfaces.progress import ProgressReporter
from pilotrag.interfaces.runtime import Telemetry
from pilotrag.pipelines.health import HealthReport, validate_setup
from pilotrag.pipelines.index_lifecycle import IndexLifecycle
from pilotrag.pipelines.indexing import IngestionService
from pilotrag.pipelines.query import QueryService

logger = logging.getLogger(__name__)


class Engine:
    """Owns the RAG services; the facade, CLI and future API all call this."""

    def __init__(
        self,
        *,
        settings: DocumentsSettings,
        source: DocumentSource,
        embeddings: EmbeddingModel,
        lifecycle: IndexLifecycle,
        ingestion: IngestionService,
        query_service: QueryService,
        fingerprint: IndexFingerprint,
        telemetry: Telemetry | None = None,
    ) -> None:
        """Store the composed services; no I/O happens here."""
        self._settings = settings
        self._source = source
        self._embeddings = embeddings
        self._lifecycle = lifecycle
        self._ingestion = ingestion
        self._query_service = query_service
        self._fingerprint = fingerprint
        self._telemetry = telemetry

    @property
    def fingerprint(self) -> IndexFingerprint:
        """Return the configuration fingerprint used for compatibility checks."""
        return self._fingerprint

    def ingest(
        self,
        *,
        dry_run: bool = False,
        progress: ProgressReporter | None = None,
    ) -> IngestionReport:
        """Run one explicit ingestion and return its report.

        Every run builds a fresh index generation and atomically promotes it.

        Args:
            dry_run: When True, plan the run without embedding or writing the index.
            progress: Optional progress reporter receiving pipeline events.

        Returns:
            The ingestion report with counts, failures and the index fingerprint.

        Raises:
            NoDocumentsFoundError: If the source contains no supported files.
            IngestionError: If reading fails in ``fail`` mode or staging fails.
            IndexLockedError: If another run holds the ingestion lock.
        """
        return self._ingestion.run(dry_run=dry_run, progress=progress)

    def query(
        self,
        question: str,
        *,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
    ) -> Answer:
        """Answer ``question`` from the active index.

        Args:
            question: The user question; must be non-empty.
            top_k: Optional per-query override of the configured top_k.
            filters: Optional metadata equality filter for retrieval.

        Returns:
            The answer with sources, or an insufficient-evidence answer.

        Raises:
            InvalidQueryError: If the question is empty or too long.
            IndexNotFoundError: If no index has been ingested.
            IndexIncompatibleError: If the index fingerprint differs.
            ProviderError: If embedding or generation fails after retries.
        """
        return self._query_service.run(question, top_k=top_k, filters=filters)

    async def aquery(
        self,
        question: str,
        *,
        top_k: int | None = None,
        filters: MetadataFilter | None = None,
    ) -> Answer:
        """Async twin of ``query``; runs the synchronous pipeline off the event loop.

        Args:
            question: The user question; must be non-empty.
            top_k: Optional per-query override of the configured top_k.
            filters: Optional metadata equality filter for retrieval.

        Returns:
            The same result as ``query``.

        Raises:
            InvalidQueryError: If the question is empty or too long.
            IndexNotFoundError: If no index has been ingested.
            ProviderError: If embedding or generation fails after retries.
        """
        return await asyncio.to_thread(
            self._query_service.run,
            question,
            top_k=top_k,
            filters=filters,
        )

    def validate(self, *, probe_providers: bool = False) -> HealthReport:
        """Validate configuration, source and index state without side effects.

        Args:
            probe_providers: When True, send a tiny embedding request to the provider.

        Returns:
            The aggregated health report.

        Raises:
            ConfigurationError: If the configuration itself is invalid.
        """
        return validate_setup(
            self._settings,
            self._source,
            self._lifecycle,
            self._embeddings,
            probe_providers=probe_providers,
        )

    def close(self) -> None:
        """Release provider and store resources; safe to call more than once."""
        self._lifecycle.invalidate()

    def __enter__(self) -> Engine:
        """Return self for context-manager usage."""
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        """Release resources on exit."""
        self.close()
