# Known issues and limitations

Current as of 0.1.0 (the first public release, not yet published)
([release notes](release-notes.md)). Remove an item here when it is
fixed and record the fix in the release notes.

## Functional limits

| # | Issue | Impact | Workaround / plan |
| --- | --- | --- | --- |
| KI-01 | **No incremental ingestion.** Every `ingest` is a full rebuild into a fresh generation | Re-embeds unchanged files; slow on large corpora | Keep corpora small; Phase 4 adds a manifest (ids and content hashes are already stored) |
| KI-02 | **Only a Markdown loader** (`.md`, `.markdown`) | Other formats are not ingested | Write a `DocumentLoader` plugin ([integration design](../technical-design/integration-design.md)) |
| KI-03 | **Only the Chroma vector store** | Single-process, single-writer local index | Implement a `VectorStoreFactory` plugin |
| KI-04 | **Only dense retrieval, no reranker** (`none` is a pass-through) | No hybrid or cross-encoder quality gains | Plugins; adopt only if the evaluation harness shows a gain |
| KI-05 | **Bootstrap reads the index path from the vector store's `path` option** rather than a dedicated top-level setting | A custom vector store provider must expose `path` for the index location | Keep a `path` option in custom vector store sections |
| KI-06 | **Ollama embedder without `dimension` still probes the server at startup** | Building the engine needs Ollama reachable | Set `embeddings.dimension` (Ollama) or use the default Hugging Face embedder |
| KI-08 | `insufficient_evidence` only triggers when retrieval returns nothing (or all below `min_score`) | Small local models can still guess from weak matches | Set `retrieval.min_score`; use a stronger chat model |
| KI-09 | Character-based chunking only (`unit: characters`) | Chunk size is not token-aware | Custom chunker plugin |
| KI-10 | `documents.max_file_size_mb` accepts non-positive values | They silently skip every file | Use a positive value |
| KI-11 | Single-process, single-writer local scale; no multi-tenant access control; no HTTP API or UI | Not a multi-user service | Embed in a host app that enforces access; service mode planned for Phase 3 |
| KI-12 | Prompt-injection defence is best effort | A model can follow malicious text in documents | Do not index untrusted content ([ADR-0008](../architecture/architecture-decisions/ADR-0008-untrusted-context-prompt-policy.md)) |
| KI-13 | The ingestion lock waits 10 s then fails; a crashed run can leave `.ingest.lock` | `index_locked` | Remove the lock file when no run is active |

## Concurrency and storage

| # | Issue | Impact | Workaround / plan |
| --- | --- | --- | --- |
| KI-20 | On POSIX there is a small window where a query thread reopening the old generation between the two `invalidate()` calls in `commit` can race with cleanup of the superseded generation | On Windows `rmtree` of the old generation fails and is retried on the next ingest (a leftover directory) | Harmless to results; next ingest removes it |
| KI-21 | The legacy-chromadb fallback in `close()` (chromadb without `Client.close()`) is untested; only chromadb 1.5.9 is tested | Possible resource handling differences on older chromadb | Use a current chromadb 1.x |
| KI-22 | Two `RAG` instances on the same index path share one chromadb system (reference-counted) | Safe, but closing order is managed by chromadb | None needed |
| KI-23 | **An ingest run in another process (cron, Task Scheduler, CI) is not picked up by an already-running application**: the lifecycle keeps the index generation it opened and only switches after an in-process ingest | The app keeps answering from the old index; on POSIX the ingest's cleanup can remove the old generation while it is still open | Restart the app (or create a new `RAG`) after a scheduled ingest; see [README Step 8](../../README.md#step-8-keep-the-index-up-to-date) |

## Packaging and distribution

| # | Issue | Impact | Workaround / plan |
| --- | --- | --- | --- |
| KI-31 | **The `local` extra pulls torch** (via sentence-transformers) | Large install | Use `pilotrag[ollama,chroma]` plus Ollama embeddings (`provider: ollama`) for a light install |
| KI-32 | **First Hugging Face run needs network** to download about 130 MB | Fails on offline hosts with an empty cache | Pre-populate `HF_HOME` and set `HF_HUB_OFFLINE=1` ([troubleshooting](../operations/troubleshooting.md#hugging-face-embedder)) |
| KI-33 | Hugging Face prints a "Loading weights" progress bar, an `HF_TOKEN` warning and (Windows) a symlink-cache warning to stderr | Noisy stderr | Harmless; set `HF_TOKEN` or ignore |
| KI-34 | **Windows long paths when installing `pilotrag[local]`**: PyTorch ships very deeply nested files, so `pip install` fails with `OSError: [Errno 2] No such file or directory` if the virtual environment sits in a long folder path (over ~120 characters) | Install aborts part-way | Create the venv in a short path (e.g. `C:
envs\kb`) or enable Windows long paths |
