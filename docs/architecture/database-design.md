# Database design (on-disk index)

PilotRAG uses **no relational database and no database server**. All state is a
directory on disk, `vector_store.path` (default `./.pilotrag/index`), written
through the `VectorStoreFactory` port. The only built-in store is Chroma in
embedded `PersistentClient` mode. Layout constants live in
`src/pilotrag/interfaces/index_layout.py`; the lifecycle logic in
`pipelines/index_lifecycle.py`; Chroma specifics in
`vector_stores/providers/chroma.py`.

## Directory layout

```text
.pilotrag/index/                    # vector_store.path
├── CURRENT                         # text file: active generation id (run id) + newline
├── CURRENT.tmp                     # transient, replaced atomically over CURRENT
├── .ingest.lock                    # advisory file lock held while ingesting
├── .staging-<run_id>/              # transient: generation being built
│   ├── <Chroma files>
│   └── index_meta.json             # written just before promotion
└── generations/
    └── <run_id>/                   # one complete, immutable index
        ├── index_meta.json
        └── <Chroma files>          # chroma.sqlite3 and HNSW segment folders
```

| Name | Constant | Purpose |
| --- | --- | --- |
| `CURRENT` | `CURRENT_FILE` | Pointer to the active generation. Replaced with write-temp plus `os.replace`, so readers see the old or the new value, never a partial one |
| `generations/` | `GENERATIONS_DIR` | Promoted, queryable indexes |
| `.staging-<run_id>` | `STAGING_PREFIX` | Index under construction; renamed to `generations/<run_id>` on success (rename retried up to 5 times for Windows file-handle lag) |
| `index_meta.json` | `META_FILE` | Fingerprint and run facts for the generation |
| `.ingest.lock` | `LOCK_FILE` | `filelock` lock; 10 s timeout then `index_locked` |

Keep this directory outside `documents.path`.

### Lifecycle states

```mermaid
stateDiagram-v2
    [*] --> Empty
    Empty --> Staging: ingest starts (lock held)
    Staging --> Verified: all chunks stored, count matches
    Staging --> Empty: failure (staging abandoned, CURRENT unchanged)
    Verified --> Active: write meta, rename to generations/run_id, replace CURRENT
    Active --> Staging: next ingest
    Active --> Active: old generations removed (best effort)
```

If `CURRENT` is missing or points to a missing directory, `IndexLifecycle`
picks the newest generation (by `created_at`) whose `index_meta.json` is valid
and rewrites `CURRENT`, logging a warning. With no valid generation the error is
`index_not_found`.

## `index_meta.json`

Written with sorted keys by `build_index_meta`:

```json
{
  "fingerprint": { "schema_version": 1, "embedding_provider": "huggingface", "...": "..." },
  "run_id": "ddd9988312e04a33a47d233bbd3484e8",
  "created_at": 1790000000.0,
  "pilotrag_version": "0.1.0",
  "counts": { "documents": 2, "chunks": 4 },
  "status": "committed"
}
```

| Field | Meaning |
| --- | --- |
| `fingerprint` | The `IndexFingerprint` that produced the generation |
| `run_id` | uuid4 hex of the ingestion run; also the generation directory name |
| `created_at` | Unix timestamp used for pointer recovery |
| `pilotrag_version` | Library version that wrote it |
| `counts` | Documents and chunks indexed |
| `status` | Always `committed` for promoted generations |

A file without a `fingerprint` key, or unreadable JSON, counts as missing
metadata (`index_corrupted` when it is the active generation).

## Fingerprint fields

`IndexFingerprint` (`core/fingerprint.py`, frozen model):

| Field | Source |
| --- | --- |
| `schema_version` | Index format version, currently `1` |
| `embedding_provider` | `embeddings.provider` from config |
| `embedding_model` | The embedder's `model_id` |
| `embedding_dimension` | Embedder dimension; probed with one tiny request if the provider does not know it yet |
| `chunker_name` | Chunker `name` |
| `chunker_params` | Chunker `fingerprint()` (for `recursive_markdown`: size, overlap, unit and similar) |
| `reader_names` | Sorted names of the resolved loaders |
| `embedding_params` | Embedder-specific parameters from the optional `fingerprint_params()`; Hugging Face returns `normalize`, `query_instruction`, `document_instruction`, `revision` ([ADR-0012](architecture-decisions/ADR-0012-embedding-params-in-fingerprint.md)) |

At query time the stored fingerprint is compared field by field with the one
computed from the current configuration; differences raise
`IndexIncompatibleError` listing the field names. See
[ADR-0004](architecture-decisions/ADR-0004-index-fingerprint-compatibility.md).

## Chroma collection and metadata

- One collection per generation, named by `vector_store.collection` (default
  `pilotrag`; names are validated: 3-512 characters from `[a-zA-Z0-9._-]`, alphanumeric at both ends),
  created with `{"hnsw:space": "cosine"}`.
- Score returned to callers is `1 - cosine_distance`.
- Insert batches of 1000.

Per chunk, Chroma stores:

| Chroma field | Content |
| --- | --- |
| `ids` | Chunk id (see below) |
| `embeddings` | The vector |
| `documents` | The chunk text |
| `metadatas` | Flat scalar metadata, below |

Stored metadata keys:

| Key | Type | Meaning |
| --- | --- | --- |
| `chunk_id` | str | Same as the Chroma id |
| `document_id` | str | Deterministic document id |
| `ordinal` | int | Chunk position within the document |
| `relative_path` | str | Path relative to `documents.path` |
| `start_offset`, `end_offset` | int | Character offsets into the document text |
| `heading_path` | str | e.g. `Pilot Handbook > Recurrency`, empty if none |
| `doc_<name>` | str/int/float/bool | Every other scalar field from the document metadata (title, frontmatter fields); `None` and non-scalar values are dropped |

`MetadataFilter(equalities={...})` maps built-in keys directly and every other
key to `doc_<key>`; several keys are combined with AND (translated to a Chroma `{"$and": [...]}` clause).

## Identifiers

`core/ids.py`:

| Id | Definition |
| --- | --- |
| `document_id` | `sha256(relative_path)[:32]` |
| `chunk_id` | `sha256(document_id \0 ordinal \0 chunker_fingerprint \0 text)[:32]` |
| `run_id` | `uuid4().hex` (also the generation name) |
| content hash | full `sha256` of the file bytes, stored in `SourceDocument.content_hash` |

Same path, ordinal, chunker settings and text always yield the same chunk id
([ADR-0005](architecture-decisions/ADR-0005-deterministic-ids.md)). This is
groundwork for incremental ingestion, which is not implemented.

## Concurrency and safety

- One writer: the ingest holds `.ingest.lock` for the whole run.
- Readers open the active generation read-side only after the fingerprint check
  and cache the store per `IndexLifecycle`; after a commit the cache is
  invalidated so the next query reopens the new generation.
- Closing a store must not disturb other stores in the same process.
  `close()` only calls `client.close()` (chromadb reference-counts clients per path); two `RAG` instances on the same index path share one chromadb system safely.
- Disk use during ingest is roughly twice the index size (old and new
  generation coexist until the swap).

## Not stored

No document originals, no query history, no answers and no user data. Deleting
the index directory loses nothing but the index; re-run `pilotrag ingest`.
