"""Ingestion use case: two-pass read/chunk, staged embedding and safe promotion."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from pilotrag._version import __version__
from pilotrag.core.exceptions import IngestionError, NoDocumentsFoundError
from pilotrag.core.fingerprint import IndexFingerprint
from pilotrag.core.runtime_defaults import SystemClock, SystemIdGenerator
from pilotrag.core.types import (
    ChunkRecord,
    EmbeddedChunk,
    FileFailure,
    IngestionReport,
    SourceDocument,
    SourceRef,
)
from pilotrag.interfaces.chunker import Chunker
from pilotrag.interfaces.document_loader import DocumentLoader
from pilotrag.interfaces.document_source import DocumentSource
from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.interfaces.progress import ProgressReporter
from pilotrag.interfaces.runtime import Clock, IdGenerator, Telemetry
from pilotrag.pipelines.index_lifecycle import IndexLifecycle, build_index_meta

logger = logging.getLogger(__name__)


class IngestionService:
    """Runs one explicit ingestion: discover, read, chunk, embed, persist, promote."""

    def __init__(
        self,
        source: DocumentSource,
        loaders: Sequence[DocumentLoader],
        chunker: Chunker,
        embeddings: EmbeddingModel,
        lifecycle: IndexLifecycle,
        fingerprint: IndexFingerprint,
        *,
        on_error: str = "fail",
        embed_batch_size: int = 32,
        clock: Clock | None = None,
        id_generator: IdGenerator | None = None,
        telemetry: Telemetry | None = None,
    ) -> None:
        """Store the pipeline components and policy settings."""
        self._source = source
        self._loaders = list(loaders)
        self._chunker = chunker
        self._embeddings = embeddings
        self._lifecycle = lifecycle
        self._fingerprint = fingerprint
        self._on_error = on_error
        self._embed_batch_size = embed_batch_size
        self._clock = clock if clock is not None else SystemClock()
        self._ids = id_generator if id_generator is not None else SystemIdGenerator()
        self._telemetry = telemetry

    def run(
        self,
        *,
        dry_run: bool = False,
        progress: ProgressReporter | None = None,
    ) -> IngestionReport:
        """Execute one ingestion run and return its report.

        Raises:
            NoDocumentsFoundError: If the source contains no supported files.
            IngestionError: If reading fails in ``fail`` mode or staging fails.
            IndexLockedError: If another run holds the lock.
        """
        started = self._clock.monotonic()
        run_id = self._ids.new_id()
        lock = self._lifecycle.acquire_write_lock()
        try:
            return self._run_locked(run_id, started, dry_run, progress)
        finally:
            lock.release()

    def _run_locked(
        self,
        run_id: str,
        started: float,
        dry_run: bool,
        progress: ProgressReporter | None,
    ) -> IngestionReport:
        """Run the pipeline while holding the write lock."""
        logger.info("Ingestion started", extra={"run_id": run_id, "dry_run": dry_run})
        refs = list(self._source.discover())
        if not refs:
            raise NoDocumentsFoundError(
                "No supported documents found in the configured source.",
                hint="Add files matching 'documents.extensions' to the documents path.",
            )
        outcome = self._read_and_chunk(refs, progress)
        failures, documents, chunks = outcome.failures, outcome.documents, outcome.chunks
        if self._on_error == "fail" and failures:
            raise IngestionError(
                "Ingestion aborted: "
                + "; ".join(f"{f.relative_path}: {f.message}" for f in failures[:5]),
                hint="Fix the listed files or set documents.on_error: skip.",
            )
        if outcome.skipped == len(refs):
            raise NoDocumentsFoundError(
                f"None of the {len(refs)} discovered files has a registered loader.",
                hint="Check 'documents.extensions' against the installed document loaders.",
            )
        if dry_run:
            return self._report(run_id, started, refs, outcome, dry_run=True)
        self._embed_and_commit(run_id, chunks, len(documents), progress)
        report = self._report(run_id, started, refs, outcome, dry_run=False)
        logger.info(
            "Ingestion finished",
            extra={
                "run_id": run_id,
                "status": report.status,
                "documents": report.processed,
                "skipped": report.skipped,
                "chunks": report.chunks_indexed,
                "duration_s": report.duration_s,
            },
        )
        return report

    def _read_and_chunk(
        self,
        refs: Sequence[SourceRef],
        progress: ProgressReporter | None,
    ) -> _ReadOutcome:
        """Pass 1: read, normalize and chunk every file, collecting per-file outcomes.

        Files without a matching loader are counted as skipped (not failures).
        Read errors, empty documents and chunker errors become ``FileFailure``
        entries so the ``on_error`` policy applies uniformly to all of them.
        """
        outcome = _ReadOutcome()
        for ref in refs:
            loader = self._loader_for(ref)
            if loader is None:
                logger.info("Skipping file without a matching loader: %s", ref.relative_path)
                outcome.skipped += 1
                continue
            try:
                document = loader.read(ref)
            except Exception as exc:
                outcome.failures.append(_failure(ref, exc, "read_error"))
                continue
            if not document.text.strip():
                outcome.failures.append(
                    FileFailure(
                        relative_path=ref.relative_path,
                        error_code="empty_document",
                        message="File contains no extractable text.",
                    ),
                )
                continue
            try:
                document_chunks = self._chunker.chunk(document)
            except Exception as exc:
                outcome.failures.append(_failure(ref, exc, "chunking_error"))
                continue
            outcome.documents.append(document)
            outcome.chunks.extend(document_chunks)
            if progress is not None:
                progress.on_event("file_done", relative_path=ref.relative_path)
        return outcome

    def _loader_for(self, ref: SourceRef) -> DocumentLoader | None:
        """Return the loader whose extensions match the file."""
        name = ref.relative_path.rsplit(".", 1)[-1].lower()
        suffix = f".{name}" if "." in ref.relative_path else ""
        for loader in self._loaders:
            if suffix in loader.extensions:
                return loader
        return None

    def _embed_and_commit(
        self,
        run_id: str,
        chunks: Sequence[ChunkRecord],
        document_count: int,
        progress: ProgressReporter | None,
    ) -> None:
        """Pass 2: embed all chunks into staging, verify counts and promote."""
        staging = self._lifecycle.create_staging(run_id)
        try:
            embedded = 0
            for start in range(0, len(chunks), self._embed_batch_size):
                batch = list(chunks[start : start + self._embed_batch_size])
                vectors = self._embeddings.embed_documents(
                    [chunk.text for chunk in batch],
                )
                pairs = zip(batch, vectors, strict=True)
                staging.add(
                    [EmbeddedChunk(chunk=chunk, vector=vector) for chunk, vector in pairs],
                )
                embedded += len(batch)
                if progress is not None:
                    progress.on_event("embedding", done=embedded, total=len(chunks))
            stored = staging.count()
            if stored != len(chunks):
                raise IngestionError(
                    f"Staging verification failed: stored {stored} of {len(chunks)} chunks.",
                    hint="Check provider logs; the index was left unchanged.",
                )
            meta = build_index_meta(
                self._fingerprint,
                run_id,
                document_count,
                len(chunks),
                __version__,
            )
            staging.close()
            self._lifecycle.commit(run_id, meta)
            if self._telemetry is not None:
                self._telemetry.record("ingest_committed", run_id=run_id, chunks=len(chunks))
        finally:
            staging.close()

    def _report(
        self,
        run_id: str,
        started: float,
        refs: Sequence[SourceRef],
        outcome: _ReadOutcome,
        *,
        dry_run: bool,
    ) -> IngestionReport:
        """Build the run report from the pass-1 outcome."""
        return IngestionReport(
            run_id=run_id,
            status="partial" if outcome.failures else "success",
            discovered=len(refs),
            processed=len(outcome.documents),
            skipped=outcome.skipped,
            failed=list(outcome.failures),
            chunks_indexed=len(outcome.chunks),
            duration_s=round(self._clock.monotonic() - started, 3),
            fingerprint=self._fingerprint.model_dump(),
            dry_run=dry_run,
        )


@dataclass
class _ReadOutcome:
    """Pass-1 results: loaded documents, their chunks, failures and skip count."""

    documents: list[SourceDocument] = field(default_factory=list)
    chunks: list[ChunkRecord] = field(default_factory=list)
    failures: list[FileFailure] = field(default_factory=list)
    skipped: int = 0


def _failure(ref: SourceRef, exc: Exception, default_code: str) -> FileFailure:
    """Convert a per-file exception into a FileFailure."""
    return FileFailure(
        relative_path=ref.relative_path,
        error_code=getattr(exc, "code", default_code),
        message=str(exc),
    )
