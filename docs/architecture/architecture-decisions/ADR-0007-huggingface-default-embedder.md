# ADR-0007: Hugging Face sentence-transformers as the default embedder

Status: Accepted (implemented and verified; ships in the next release)

## Context

The Ollama embedder required a running server and a pulled embedding model, made
a probe request at engine build time, and was the main first-run friction.
PilotRAG is published as a free library: the default should work with
`pip install` and no server or account for embeddings.

## Decision

Add a `huggingface` embeddings provider backed by `sentence-transformers` and make
it the documented default:

- install extra `huggingface`; the `local` extra is huggingface + ollama + chroma;
- model `BAAI/bge-small-en-v1.5` (384 dimensions, MIT license, strong small
  English model); alternative `sentence-transformers/all-MiniLM-L6-v2`;
- runs in-process, no API key; first use downloads the model into the Hugging
  Face cache (`HF_HOME`; `HF_HUB_OFFLINE=1` forbids network access);
- settings: `model`, `device` (null = auto), `normalize` (true), `batch_size`
  (32), `query_instruction` (prefix for queries only), `document_instruction`,
  `cache_dir`, `trust_remote_code` (false), `revision`;
- install extra `huggingface = sentence-transformers>=3,<7`; provider module
  `embeddings/providers/huggingface.py`; building the engine loads the model (the
  dimension is needed for the fingerprint) without an embedding call;
- errors: `missing_extra`, `config_error` for an unknown model or revision,
  `provider_unavailable` for download failures, `provider_response` for encode failures;
- Ollama stays available as an embeddings provider and remains the chat provider.

## Consequences

- Zero-server embeddings; the dimension is known from the model, avoiding the
  startup probe.
- The first run needs network access (documented in
  [known issues](../../releases/known-issues.md)) and a larger install
  (torch via sentence-transformers).
- Embeddings run on the host's CPU/GPU in the calling process.
- Existing indexes built with Ollama embeddings are incompatible after changing
  provider or model; the fingerprint
  ([ADR-0004](ADR-0004-index-fingerprint-compatibility.md)) forces a re-ingest.
- `trust_remote_code` defaults to false to avoid executing model-repository code.
