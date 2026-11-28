"""Index lifecycle: locking, generation layout, pointer swap and recovery."""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock

from pilotrag.core.exceptions import (
    IndexCorruptedError,
    IndexIncompatibleError,
    IndexLockedError,
    IndexNotFoundError,
)
from pilotrag.core.fingerprint import IndexFingerprint
from pilotrag.core.types import EmbeddedChunk, MetadataFilter, RetrievedChunk
from pilotrag.interfaces.index_layout import (
    CURRENT_FILE,
    GENERATIONS_DIR,
    LOCK_FILE,
    META_FILE,
    STAGING_PREFIX,
)
from pilotrag.interfaces.vector_store import VectorStore, VectorStoreFactory

logger = logging.getLogger(__name__)

LOCK_TIMEOUT_S = 10.0


class IndexLifecycle:
    """Owns the on-disk index layout, write locking and generation promotion.

    Concurrency design: the active query store is wrapped in a reference-counted
    ``_StoreHandle`` guarded by one ``threading.Lock``. Every store operation made
    through the view returned by ``store_for_query`` leases the current handle for
    the duration of the call. ``invalidate`` (called after an in-process ingest
    promotes a new generation, or on close) only *retires* the handle; the
    underlying store is closed by whichever thread drops the last lease. So a query
    in flight on a worker thread (``aquery``) never has its store closed under it,
    and the next operation transparently opens the newly promoted generation.
    """

    def __init__(
        self,
        base_location: str,
        store_factory: VectorStoreFactory,
    ) -> None:
        """Store the index location and store factory."""
        self._base = Path(base_location)
        self._store_factory = store_factory
        self._lock = threading.Lock()
        self._active: _StoreHandle | None = None
        self._query_fingerprint: IndexFingerprint | None = None

    @property
    def base_location(self) -> Path:
        """Return the base index directory."""
        return self._base

    def acquire_write_lock(self) -> FileLock:
        """Acquire the advisory ingestion lock.

        Raises:
            IndexLockedError: If another process holds the lock.
        """
        self._base.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(self._base / LOCK_FILE), timeout=LOCK_TIMEOUT_S)
        try:
            lock.acquire()
        except TimeoutError as exc:
            raise IndexLockedError(
                "Another ingestion run holds the index lock.",
                hint="Wait for the running ingestion to finish, or remove the stale lock file.",
            ) from exc
        return lock

    def compute_fingerprint(self, fingerprint: IndexFingerprint) -> None:
        """Remember the current configuration fingerprint for compatibility checks."""
        self._query_fingerprint = fingerprint

    def store_for_query(self) -> VectorStore:
        """Return a view of the active store, validating presence and fingerprint.

        The returned object is safe to use from several threads and across an
        in-process re-ingest: each call leases whichever generation is active at
        that moment. Its ``close`` is a no-op; the lifecycle owns the store.

        Raises:
            IndexNotFoundError: If no index has been ingested.
            IndexIncompatibleError: If the fingerprint differs from current config.
            IndexCorruptedError: If the active generation metadata is unreadable.
        """
        self._release(self._lease())
        return _ActiveStoreView(self)

    def check_index(self) -> None:
        """Validate the active generation read-only: no pointer repair, no store opened.

        Raises:
            IndexNotFoundError: If no index has been ingested.
            IndexIncompatibleError: If the fingerprint differs from current config.
            IndexCorruptedError: If the active generation metadata is unreadable.
        """
        self._check_generation(self._resolve_active_generation(repair=False))

    def invalidate(self) -> None:
        """Retire the cached query store so the next operation reopens the index.

        The retired store is closed immediately when no operation is using it,
        otherwise by the last in-flight operation when it finishes.
        """
        with self._lock:
            handle, self._active = self._active, None
            if handle is None:
                return
            handle.retired = True
            should_close = handle.leases == 0
        if should_close:
            handle.store.close()

    def create_staging(self, run_id: str) -> VectorStore:
        """Create a staging store for a new generation."""
        return self._store_factory.create_staging(self._base, run_id)

    def commit(self, run_id: str, meta: dict[str, object]) -> None:
        """Promote the staging generation and invalidate the cached store."""
        staging = self._base / (STAGING_PREFIX + run_id)
        write_generation_meta(staging, meta)
        if read_generation_meta(staging) is None:
            raise IndexCorruptedError("Staging metadata could not be written.")
        # Retire the old store first so, when idle, its file handles are released
        # before promote() removes the superseded generation (required on Windows).
        self.invalidate()
        self._store_factory.promote(self._base, run_id)
        # Drop any store a concurrent query reopened on the old generation meanwhile.
        self.invalidate()

    def _lease(self) -> _StoreHandle:
        """Return the active handle with one more lease, opening it if needed."""
        with self._lock:
            if self._active is None:
                self._active = _StoreHandle(self._open_active_store())
            self._active.leases += 1
            return self._active

    def _release(self, handle: _StoreHandle) -> None:
        """Drop one lease; close the store if it was retired and is now unused."""
        with self._lock:
            handle.leases -= 1
            should_close = handle.retired and handle.leases == 0
        if should_close:
            handle.store.close()

    def _open_active_store(self) -> VectorStore:
        """Validate the active generation first, then open its store.

        Checking metadata before opening means a corrupted or incompatible index
        never leaves an opened (leaked) store behind.
        """
        generation = self._resolve_active_generation(repair=True)
        self._check_generation(generation)
        return self._store_factory.open(self._base / GENERATIONS_DIR / generation, create=False)

    def _check_generation(self, generation: str) -> None:
        """Validate one generation's metadata and fingerprint without opening it."""
        meta = read_generation_meta(self._base / GENERATIONS_DIR / generation)
        if meta is None:
            raise IndexCorruptedError(
                f"Index metadata missing for generation '{generation}'.",
                hint="Re-run 'pilotrag ingest' to rebuild the index.",
            )
        stored = IndexFingerprint.model_validate(meta["fingerprint"])
        if self._query_fingerprint is not None:
            diffs = stored.differences(self._query_fingerprint)
            if diffs:
                raise IndexIncompatibleError(
                    "Index was built with a different configuration: " + ", ".join(diffs),
                    hint="Re-run 'pilotrag ingest' to rebuild the index with current settings.",
                    differences=list(diffs),
                )

    def _resolve_active_generation(self, *, repair: bool) -> str:
        """Return the active generation id, optionally repairing a broken pointer."""
        pointer = self._base / CURRENT_FILE
        if pointer.is_file():
            generation = pointer.read_text(encoding="utf-8").strip()
            if generation and (self._base / GENERATIONS_DIR / generation).is_dir():
                return generation
        candidates = self._valid_generations()
        if not candidates:
            raise IndexNotFoundError(
                f"No index found at {self._base}",
                hint="Run 'pilotrag ingest' first.",
            )
        best = max(candidates, key=lambda item: (item[1], item[0]))
        if repair:
            logger.warning("Repaired index pointer to latest valid generation '%s'.", best[0])
            self._base.mkdir(parents=True, exist_ok=True)
            (self._base / (CURRENT_FILE + ".tmp")).write_text(best[0] + "\n", encoding="utf-8")
            (self._base / (CURRENT_FILE + ".tmp")).replace(self._base / CURRENT_FILE)
        return best[0]

    def _valid_generations(self) -> list[tuple[str, float]]:
        """Return (generation, created_at) pairs for generations with valid metadata."""
        generations_dir = self._base / GENERATIONS_DIR
        if not generations_dir.is_dir():
            return []
        results: list[tuple[str, float]] = []
        for child in generations_dir.iterdir():
            meta = read_generation_meta(child)
            if meta is not None:
                created_at = meta.get("created_at", 0.0)
                timestamp = created_at if isinstance(created_at, (int, float)) else 0.0
                results.append((child.name, timestamp))
        return results


class _StoreHandle:
    """A query store plus its lease count; mutated only under the lifecycle lock."""

    __slots__ = ("leases", "retired", "store")

    def __init__(self, store: VectorStore) -> None:
        """Wrap a freshly opened store."""
        self.store = store
        self.leases = 0
        self.retired = False


class _ActiveStoreView:
    """VectorStore view that leases the lifecycle's active store for every call."""

    def __init__(self, lifecycle: IndexLifecycle) -> None:
        """Bind the view to its lifecycle."""
        self._lifecycle = lifecycle

    @contextmanager
    def _leased(self) -> Iterator[VectorStore]:
        """Hold a lease on the active store for the duration of one operation."""
        handle = self._lifecycle._lease()
        try:
            yield handle.store
        finally:
            self._lifecycle._release(handle)

    def add(self, chunks: Sequence[EmbeddedChunk]) -> None:
        """Delegate to the active store."""
        with self._leased() as store:
            store.add(chunks)

    def search(
        self,
        vector: Sequence[float],
        k: int,
        filter: MetadataFilter | None,
    ) -> list[RetrievedChunk]:
        """Delegate to the active store."""
        with self._leased() as store:
            return store.search(vector, k, filter)

    def count(self) -> int:
        """Delegate to the active store."""
        with self._leased() as store:
            return store.count()

    def delete(self, ids: Sequence[str]) -> None:
        """Delegate to the active store."""
        with self._leased() as store:
            store.delete(ids)

    def close(self) -> None:
        """Do nothing: the lifecycle owns the store's lifetime."""
        return None


def build_index_meta(
    fingerprint: IndexFingerprint,
    run_id: str,
    document_count: int,
    chunk_count: int,
    pilotrag_version: str,
) -> dict[str, object]:
    """Build the metadata dict persisted with each index generation."""
    return {
        "fingerprint": fingerprint.model_dump(),
        "run_id": run_id,
        "created_at": time.time(),
        "pilotrag_version": pilotrag_version,
        "counts": {"documents": document_count, "chunks": chunk_count},
        "status": "committed",
    }


def write_generation_meta(location: Path, meta: dict[str, object]) -> None:
    """Write index metadata into a generation or staging directory."""
    location.mkdir(parents=True, exist_ok=True)
    (location / META_FILE).write_text(
        json.dumps(meta, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def read_generation_meta(location: Path) -> dict[str, object] | None:
    """Read index metadata from a generation directory, or None if absent."""
    meta_path = location / META_FILE
    if not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(meta, dict) or "fingerprint" not in meta:
        return None
    return meta
