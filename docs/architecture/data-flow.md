# Data flow

## Ingestion flow

One `RAG.ingest()` / `pilotrag ingest` call. Pass 1 (read and chunk) costs no
embedding work, so a bad corpus fails cheaply in `on_error: fail` mode.

```mermaid
sequenceDiagram
    autonumber
    participant U as Caller (CLI / RAG.ingest)
    participant S as IngestionService
    participant L as IndexLifecycle
    participant Src as DocumentSource
    participant Ld as DocumentLoader
    participant Ch as Chunker
    participant Em as EmbeddingModel
    participant St as VectorStore (staging)
    U->>S: run(dry_run)
    S->>L: acquire_write_lock() (.ingest.lock, 10 s)
    S->>Src: discover()
    Src-->>S: SourceRefs (policy applied)
    Note over S: none found -> NoDocumentsFoundError
    loop each file (pass 1)
        S->>Ld: read(ref)
        Ld-->>S: SourceDocument (or per-file failure)
    end
    Note over S: on_error=fail and any failure -> IngestionError (no embedding spend)
    S->>Ch: chunk(document) for every document
    alt dry_run
        S-->>U: IngestionReport(dry_run=true)
    else
        S->>L: create_staging(run_id)
        L-->>S: store at .staging-run_id
        loop batches (pass 2)
            S->>Em: embed_documents(texts)
            S->>St: add(EmbeddedChunk[])
        end
        S->>St: count() must equal chunks
        S->>L: commit(run_id, index_meta)
        Note over L: write index_meta.json, rename staging to generations/run_id, replace CURRENT, delete old generations
        S-->>U: IngestionReport(success or partial)
    end
    S->>L: release lock
```

Failure behaviour: any exception before `commit` leaves `CURRENT` and the active
generation untouched; the staging directory is abandoned. Details of the files:
[database-design.md](database-design.md).

## Query flow

```mermaid
sequenceDiagram
    autonumber
    participant U as Caller (CLI / RAG.query / aquery)
    participant Q as QueryService
    participant L as IndexLifecycle
    participant R as DenseRetriever
    participant Em as EmbeddingModel
    participant St as VectorStore (active generation)
    participant P as PromptBuilder
    participant M as ChatModel (Ollama)
    U->>Q: run(question, top_k, filters)
    Q->>Q: validate (non-empty, <= 10000 chars)
    Q->>Q: QueryTransformer.transform (identity)
    Q->>R: retrieve(query)
    R->>L: store_for_query()
    Note over L: first call: resolve CURRENT, open store, compare fingerprint -> IndexNotFound / IndexIncompatible / IndexCorrupted
    R->>Em: embed_query(text)
    R->>St: search(vector, k, filter)
    St-->>R: RetrievedChunks (score = 1 - cosine distance)
    Q->>Q: drop chunks below min_score; Reranker; keep max_context_chunks
    alt no chunks left
        Q-->>U: Answer(status=insufficient_evidence), LLM not called
    else
        Q->>P: build(question, contexts)
        P-->>Q: system + user messages ([S1]..[Sn] blocks)
        Q->>M: generate(messages)
        M-->>Q: ChatResult (text, usage)
        Q-->>U: Answer(status=answered, sources, usage, run_id)
    end
```

`aquery` runs this same synchronous pipeline on a worker thread
(`asyncio.to_thread`). Scores are cosine similarities in roughly -1..1; higher is
more similar.

## Config and component wiring

```mermaid
flowchart LR
    Y["pilotrag.yaml"] --> LD["config_loader\n(env overlay, ${ENV}, validation)"]
    ENV["PILOTRAG__* env vars"] --> LD
    OV["overrides=..."] --> LD
    LD --> ST["PilotRAGSettings"]
    ST --> BS["bootstrap.build_engine"]
    BS --> RG["registry.resolve(kind, name, options)"]
    RG --> FC["factory(typed_settings)"]
    FC --> EN["Engine"]
    BS --> FP["IndexFingerprint (probes embedding dimension if unknown)"]
```
