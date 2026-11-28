# Component diagram

## Layers

The dependency rule is enforced by the import-linter contracts in
`[tool.importlinter]` of `pyproject.toml`. A module may import only from its own
layer-or-below; peers in a layer are listed on one line.

```mermaid
flowchart TB
    L1["facade | cli\n(pilotrag.facade, pilotrag.cli)"]
    L2["bootstrap\n(composition root)"]
    L3["pipelines\n(indexing, query, rag/Engine, index_lifecycle, health)"]
    L4["capabilities\ngeneration | embeddings | vector_stores | ingestion | retrieval | prompts | evaluation | observability"]
    L5["interfaces\n(typing.Protocol contracts, index_layout)"]
    L6["core\n(config, types, exceptions, registry, ids, fingerprint, retry, secrets)"]
    L1 --> L2 --> L3 --> L4 --> L5 --> L6
```

Import-linter contracts (all must pass):

1. **Layered architecture**: `facade | cli` > `bootstrap` > `pipelines` >
   capabilities > `interfaces` > `core`.
2. **Capability independence**: `generation`, `embeddings`, `vector_stores`,
   `ingestion`, `retrieval`, `prompts` do not import each other.
3. **Framework confinement**: `langchain*`, `chromadb` and `typer` may not be
   imported from `core`, `interfaces`, `pipelines`, `bootstrap`, `facade`,
   `prompts`, `evaluation`, `observability`, `testing`, `ingestion`, `retrieval`.
   (`typer` lives only in `cli`; `chromadb`/`langchain*` only in provider modules.)
4. **Pipelines never import provider implementations**: they receive
   components from `bootstrap` through the ports.

The Hugging Face embedder (`embeddings/providers/huggingface.py`) follows the same
rule: `sentence_transformers` and `torch` are in the forbidden list for every
non-provider layer and are imported lazily inside the provider module only.

## Packages and providers

```mermaid
flowchart LR
    subgraph Entry
        F["facade.RAG"]
        C["cli.main"]
    end
    B["bootstrap.build_engine"]
    subgraph Pipelines
        E["Engine (rag.py)"]
        I["IngestionService (indexing.py)"]
        Q["QueryService (query.py)"]
        LC["IndexLifecycle (index_lifecycle.py)"]
        H["health.validate_setup"]
    end
    subgraph Capabilities
        SRC["ingestion.sources\nlocal_directory"]
        LDR["ingestion.loaders\nmarkdown"]
        CHK["ingestion.chunking\nrecursive_markdown"]
        EMB["embeddings.providers\nhuggingface (default), ollama"]
        VS["vector_stores.providers\nchroma"]
        RET["retrieval\ndense, identity rewriter, none reranker"]
        GEN["generation.providers\nollama"]
        PR["prompts\nDefaultPromptBuilder"]
    end
    REG["core.registry\n(REGISTRIES, ProviderSpec)"]
    F --> B
    C --> B
    B --> REG
    B --> E
    E --> I
    E --> Q
    E --> LC
    E --> H
    I --> SRC & LDR & CHK & EMB
    I --> LC
    Q --> RET & PR & GEN
    RET --> EMB
    LC --> VS
```

`bootstrap` is the only module that imports provider registration modules.
Providers are resolved by name through the registry (lazy imports) so importing
`pilotrag` never pulls in heavy dependencies.

## Query-stage composition

```text
QueryTransformer -> Retriever -> min_score filter -> Reranker -> PromptBuilder -> ChatModel -> Answer
(identity)          (dense)       (retrieval.min_score) (none)    (default)       (ollama)
```

Replacing a stage means registering another implementation; the orchestration
in `QueryService` does not change.

## Ports (`pilotrag.interfaces`)

`DocumentSource`, `DocumentLoader`, `Chunker`, `EmbeddingModel`, `VectorStore`,
`VectorStoreFactory`, `QueryableIndex`, `Retriever`, `Reranker`,
`QueryTransformer`, `ChatModel`, `PromptBuilder`, `ProgressReporter`,
`Telemetry`, `Clock`, `IdGenerator`, plus the layout constants in
`interfaces/index_layout.py`. Registry kinds and entry-point groups:
[integration design](../technical-design/integration-design.md#plugin-entry-points).
