"""Unit tests for IndexLifecycle: store leasing, thread-safety and read-only checks."""

from __future__ import annotations

import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from pilotrag.core.exceptions import IndexCorruptedError, IndexIncompatibleError
from pilotrag.core.types import EmbeddedChunk, MetadataFilter, RetrievedChunk
from pilotrag.facade import RAG
from pilotrag.interfaces.index_layout import CURRENT_FILE, GENERATIONS_DIR, META_FILE
from pilotrag.pipelines.index_lifecycle import IndexLifecycle
from pilotrag.testing.fakes import InMemoryVectorStore, InMemoryVectorStoreFactory


class ClosedStoreError(RuntimeError):
    """Raised when a store is used after close()."""


class TrackingStore:
    """Wraps a store, fails loudly when used after close, optionally slows search."""

    def __init__(self, inner: InMemoryVectorStore, search_delay_s: float) -> None:
        self._inner = inner
        self._delay = search_delay_s
        self.closed = False

    def add(self, chunks: Sequence[EmbeddedChunk]) -> None:
        self._inner.add(chunks)

    def search(
        self,
        vector: Sequence[float],
        k: int,
        filter: MetadataFilter | None,
    ) -> list[RetrievedChunk]:
        if self.closed:
            raise ClosedStoreError("search on a closed store")
        time.sleep(self._delay)
        if self.closed:
            raise ClosedStoreError("store closed while a search was in flight")
        return self._inner.search(vector, k, filter)

    def count(self) -> int:
        return self._inner.count()

    def delete(self, ids: Sequence[str]) -> None:
        self._inner.delete(ids)

    def close(self) -> None:
        self.closed = True


class TrackingFactory(InMemoryVectorStoreFactory):
    """In-memory factory that records every store opened for querying."""

    def __init__(self, search_delay_s: float = 0.0) -> None:
        super().__init__()
        self.search_delay_s = search_delay_s
        self.opened: list[TrackingStore] = []
        self._lock = threading.Lock()

    def open(self, location: Path, *, create: bool) -> Any:
        store = TrackingStore(super().open(location, create=create), self.search_delay_s)
        with self._lock:
            self.opened.append(store)
        return store


def _rag(settings: Any, overrides: dict[str, Any], factory: TrackingFactory) -> RAG:
    return RAG.from_settings(settings, overrides_components={**overrides, "store_factory": factory})


def _active_meta(index: Path) -> Path:
    generation = (index / CURRENT_FILE).read_text(encoding="utf-8").strip()
    return index / GENERATIONS_DIR / generation / META_FILE


class TestStoreLeasing:
    def test_invalidate_defers_close_until_lease_released(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
        tmp_path: Path,
    ) -> None:
        factory = TrackingFactory()
        _rag(settings, component_overrides, factory).ingest()
        lifecycle = IndexLifecycle(str(tmp_path / "index"), factory)

        handle = lifecycle._lease()
        lifecycle.invalidate()
        assert factory.opened[-1].closed is False, "in-flight lease must keep store open"
        lifecycle._release(handle)
        assert factory.opened[-1].closed is True

    def test_store_for_query_view_reopens_after_invalidate(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
        tmp_path: Path,
    ) -> None:
        factory = TrackingFactory()
        _rag(settings, component_overrides, factory).ingest()
        lifecycle = IndexLifecycle(str(tmp_path / "index"), factory)
        view = lifecycle.store_for_query()
        assert view.count() > 0
        lifecycle.invalidate()
        assert view.count() > 0
        assert len(factory.opened) == 2
        assert factory.opened[0].closed is True
        view.close()
        assert factory.opened[1].closed is False, "view.close must not close the shared store"


class TestNoLeakOnValidationFailure:
    def test_corrupted_metadata_opens_no_store(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
        tmp_path: Path,
    ) -> None:
        factory = TrackingFactory()
        _rag(settings, component_overrides, factory).ingest()
        _active_meta(tmp_path / "index").write_text("{not json", encoding="utf-8")
        lifecycle = IndexLifecycle(str(tmp_path / "index"), factory)

        with pytest.raises(IndexCorruptedError):
            lifecycle.store_for_query()
        assert factory.opened == []

    def test_incompatible_fingerprint_opens_no_store_and_lists_differences(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
    ) -> None:
        factory = TrackingFactory()
        _rag(settings, component_overrides, factory).ingest()
        settings.chunking = settings.chunking.model_copy(update={"size": 900, "overlap": 100})
        changed = _rag(settings, component_overrides, factory)

        with pytest.raises(IndexIncompatibleError) as excinfo:
            changed.query("How do users authenticate?")
        assert excinfo.value.differences
        assert any("chunker" in diff for diff in excinfo.value.differences)
        assert factory.opened == []


class TestValidateIsReadOnly:
    def test_validate_does_not_repair_pointer_or_open_stores(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
        tmp_path: Path,
    ) -> None:
        factory = TrackingFactory()
        rag = _rag(settings, component_overrides, factory)
        rag.ingest()
        pointer = tmp_path / "index" / CURRENT_FILE
        pointer.write_text("missing-generation\n", encoding="utf-8")

        report = rag.validate()

        assert report.index_present is True
        assert report.index_compatible is True
        assert pointer.read_text(encoding="utf-8") == "missing-generation\n"
        assert factory.opened == []

    def test_query_path_still_repairs_pointer(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
        tmp_path: Path,
    ) -> None:
        factory = TrackingFactory()
        rag = _rag(settings, component_overrides, factory)
        rag.ingest()
        pointer = tmp_path / "index" / CURRENT_FILE
        good = pointer.read_text(encoding="utf-8")
        pointer.write_text("missing-generation\n", encoding="utf-8")

        assert rag.query("How do users authenticate?").status == "answered"
        assert pointer.read_text(encoding="utf-8") == good

    def test_validate_reports_structured_fingerprint_diffs(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
    ) -> None:
        factory = TrackingFactory()
        _rag(settings, component_overrides, factory).ingest()
        settings.chunking = settings.chunking.model_copy(update={"size": 900, "overlap": 100})

        report = _rag(settings, component_overrides, factory).validate()

        assert report.index_compatible is False
        assert report.fingerprint_diffs
        assert all(", " not in diff for diff in report.fingerprint_diffs)
        assert factory.opened == []


class TestConcurrentQueriesDuringIngest:
    def test_queries_on_threads_survive_in_process_reingest(
        self,
        settings: Any,
        component_overrides: dict[str, Any],
    ) -> None:
        factory = TrackingFactory(search_delay_s=0.01)
        rag = _rag(settings, component_overrides, factory)
        rag.ingest()
        errors: list[BaseException] = []
        stop = threading.Event()
        progress = threading.Condition()
        completed = 0

        def query_loop() -> None:
            nonlocal completed
            while not stop.is_set():
                try:
                    answer = rag.query("How do users authenticate?")
                    assert answer.status == "answered"
                except BaseException as exc:
                    errors.append(exc)
                    with progress:
                        progress.notify_all()
                    return
                with progress:
                    completed += 1
                    progress.notify_all()

        def wait_for_more_queries(count: int) -> None:
            """Block until ``count`` further queries finished (fail, never hang).

            With fake providers a re-ingest takes milliseconds, so without this the
            main thread can finish every re-ingest before any worker is scheduled
            and no query would ever see the swapped-in index (timing-dependent on
            Linux/macOS). ``len(workers) + 1`` completions guarantee at least one
            query *started* after the call, because at most ``len(workers)`` can
            already be in flight.
            """
            with progress:
                target = completed + count
                reached = progress.wait_for(lambda: completed >= target or bool(errors), 30)
            assert reached, "query threads made no progress (deadlock?)"

        workers = [threading.Thread(target=query_loop) for _ in range(4)]
        reingests = 3
        for worker in workers:
            worker.start()
        try:
            wait_for_more_queries(len(workers))
            for _ in range(reingests):
                rag.ingest()
                wait_for_more_queries(len(workers) + 1)
        finally:
            stop.set()
            for worker in workers:
                worker.join(timeout=30)

        assert errors == []
        # One store for the initial generation plus one per swapped-in generation
        # (a query racing the swap may open extras, never fewer).
        assert len(factory.opened) >= 1 + reingests, "re-ingest must swap in the new generation"
        rag.close()
        assert all(store.closed for store in factory.opened), "no store may leak"
