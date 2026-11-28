# ADR-0012: Embedder parameters in the index fingerprint

Status: Accepted (implemented and verified; ships in 0.1.0)

## Context

[ADR-0004](ADR-0004-index-fingerprint-compatibility.md) fingerprints the embedding
provider, model and dimension. Some embedder settings change the vectors without
changing any of those: Hugging Face `normalize`, `query_instruction`,
`document_instruction` and `revision`. Mixing vectors produced with different
values silently degrades retrieval.

## Decision

- `IndexFingerprint` has a new field `embedding_params` (a dict).
- Embedders may implement an optional `fingerprint_params()`; its result is stored
  in `embedding_params`. The Hugging Face embedder returns `normalize`,
  `query_instruction`, `document_instruction` and `revision`. Embedders without the
  method contribute an empty dict.
- Comparison is the same field-by-field check, so a change makes the index
  incompatible (`index_incompatible`, `differences` includes `embedding_params`)
  and requires re-ingest.

## Consequences

- Changing normalisation, instructions or revision can no longer mix vectors.
- The field was part of the fingerprint from the first release, so no published
  index lacks it.
- Third-party embedders can opt in by adding `fingerprint_params()`.
- Settings that do not affect vectors (`device`, `batch_size`, `cache_dir`) stay
  out of the fingerprint.
