# US-008: Re-ingest without breaking the live index

**As** an operator, **I want** re-ingestion to be safe **so that** a crash or a
bad file never leaves me without a working index.

## Acceptance criteria

1. Each ingest builds `.staging-<run_id>`, verifies the stored chunk count and
   only then promotes it to `generations/<run_id>` and swaps `CURRENT`.
2. If embedding or staging fails, the previous generation stays active and
   queryable.
3. Two concurrent ingests do not both write: the second fails with
   `index_locked` after 10 seconds.
4. A lost or damaged `CURRENT` file is repaired from the newest valid
   generation.
5. Superseded generations are removed after a successful promotion.
6. A long-lived process that re-ingests in-process sees the new generation on
   the next query, and `aquery` calls from several threads are safe.

Layout: [database-design.md](../../architecture/database-design.md).
