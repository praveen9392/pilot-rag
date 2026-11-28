# ADR-0004: Index fingerprint compatibility check

Status: Accepted (extended by [ADR-0012](ADR-0012-embedding-params-in-fingerprint.md))

## Context

Changing the embedding model, its dimension, or the chunking parameters makes an
existing index inconsistent with new query embeddings. The failure is silent:
queries still return results, just wrong ones.

## Decision

Persist an `IndexFingerprint` (schema version, embedding provider/model/
dimension, chunker name and parameters, reader names) in each generation's
`index_meta.json`, next to the vector data rather than only inside Chroma
metadata. When the query store is first opened, compare it with the fingerprint
computed from the current configuration and raise `IndexIncompatibleError`
(code `index_incompatible`, with `differences`) on any mismatch. The remedy is
to re-ingest.

## Consequences

- Switching embedding model or chunking is explicit and safe.
- The embedding dimension must be known at build time: providers either report
  it or the bootstrap probes with one tiny embed request (Ollama can skip the
  probe via `dimension`).
- Behavioural tuning of chunkers or models changes the fingerprint and forces a
  re-ingest; this is announced in release notes.
- The fingerprint is store-agnostic and readable by a future incremental-indexing
  manifest.
