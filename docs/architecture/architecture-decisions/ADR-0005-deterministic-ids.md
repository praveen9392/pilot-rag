# ADR-0005: Deterministic document and chunk ids

Status: Accepted

## Context

Incremental indexing, diffing and reproducible tests need stable identity.
Random ids would force an index format change later.

## Decision

- `document_id = sha256(relative_path)[:32]`.
- `chunk_id = sha256(document_id, ordinal, chunker_fingerprint, text)[:32]`
  (NUL-separated).
- The content hash (full sha256 of file bytes) is stored separately on
  `SourceDocument`.
- Run ids are random (`uuid4().hex`) because they identify a run, not content.
- Chunkers must produce unique, deterministic chunk ids (enforced by
  `ChunkerContract`).

## Consequences

- The same corpus and configuration always yields the same chunk ids.
- Renaming a file changes its document id.
- Ids, offsets and `parent_id` are persisted now so Phase 4 incremental
  ingestion needs no format change.
