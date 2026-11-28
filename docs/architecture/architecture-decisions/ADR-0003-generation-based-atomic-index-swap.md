# ADR-0003: Generation-based atomic index swap with CURRENT pointer and file lock

Status: Accepted

## Context

Rebuilding an index in place can destroy a working index if the run fails
halfway (provider outage, crash). Two concurrent writers corrupt a local Chroma
directory. Chroma offers no multi-operation transactions.

## Decision

- Every ingest builds a fresh **generation** in `.staging-<run_id>`, verifies the
  stored chunk count, writes `index_meta.json`, renames the directory to
  `generations/<run_id>` and atomically replaces the `CURRENT` pointer file
  (write `CURRENT.tmp`, then `os.replace`). Superseded generations are deleted
  best-effort afterwards.
- Readers resolve `CURRENT` and open only that generation.
- An advisory `filelock` on `.ingest.lock` allows a single writer; contention
  fails with `index_locked` after 10 seconds.
- If `CURRENT` is missing or dangling, startup recovery picks the newest
  generation with valid metadata and repairs the pointer.
- Directory renames are retried on Windows `PermissionError`.

## Consequences

- A failed or killed run never harms the active index.
- Disk use during ingest is about double the index size.
- Every ingest is a full rebuild; incremental indexing is future work
  ([known issues](../../releases/known-issues.md)).
- The layout is store-agnostic: stores implement `create_staging`/`promote`
  through `VectorStoreFactory`.

Layout details: [database design](../database-design.md).
