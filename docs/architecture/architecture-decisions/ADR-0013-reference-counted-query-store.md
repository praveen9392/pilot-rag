# ADR-0013: Reference-counted leased query store and read-only validate

Status: Accepted (implemented and verified; ships in the next release)

## Context

`aquery` runs on worker threads, and a long-lived process may re-ingest while
queries are in flight. A single shared store that is closed on commit could be
closed under a running query; closing one Chroma store used to clear chromadb's
global cache and break other stores in the process. `validate()` also must not
change anything.

## Decision

- `IndexLifecycle` holds a reference-counted store handle guarded by a lock.
  `store_for_query()` returns a lifecycle-owned leasing view whose `close()` is a
  no-op; `invalidate()` retires the handle and the last user closes it.
- The generation metadata and fingerprint are checked before the store is opened,
  so a failed check leaks nothing.
- `IndexLifecycle.check_index()` is a read-only check used by `validate()`: no
  pointer repair, nothing opened or cached. The query path still repairs a
  damaged `CURRENT` pointer.
- Chroma `close()` only calls `client.close()` (chromadb reference-counts clients
  per path); the global `clear_system_cache()` call was removed. A fallback for
  chromadb without `close()` stops only that path's system.

## Consequences

- `aquery` from many threads and in-process re-ingest are safe.
- Closing one store or one `RAG` does not break others in the process.
- Remaining edge cases are listed in [known issues](../../releases/known-issues.md)
  (KI-20 to KI-22).
