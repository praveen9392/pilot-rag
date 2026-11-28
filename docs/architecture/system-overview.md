# System overview

PilotRAG is an in-process Python library with a thin CLI. There are no
long-running services of its own: everything runs inside the calling process and
talks to at most two local dependencies.

```mermaid
flowchart LR
    subgraph Host["Your process (Python app or pilotrag CLI)"]
        API["pilotrag.RAG / CLI"]
        ENG["Engine (pipelines)"]
        HF["Hugging Face model\n(sentence-transformers, in-process)"]
        API --> ENG
        ENG --> HF
    end
    DOCS[("Markdown folder\ndocuments.path")]
    IDX[("Chroma index on disk\nvector_store.path")]
    OLL["Ollama server\nlocalhost:11434\n(chat LLM)"]
    CACHE[("Hugging Face cache\nHF_HOME")]
    ENG -- read --> DOCS
    ENG -- read/write --> IDX
    ENG -- chat --> OLL
    HF -. first run download .-> CACHE
```

## What exists and what does not

| Concern | Reality in this release |
| --- | --- |
| Frontend / GUI | None. Interfaces are the Python API and the CLI ([CLI design](../technical-design/frontend-design.md)) |
| HTTP API | None. Planned for Phase 3 ([api-reference/openapi](../api-reference/openapi/README.md)) |
| Database | No RDBMS. State is a directory of Chroma files plus small JSON/text files ([database design](database-design.md)) |
| Background workers | None. Ingestion is an explicit call |
| Network | Only to Ollama (default localhost) and, once per model, the Hugging Face Hub |

## Runtime dependencies

| Dependency | Role | Provided by |
| --- | --- | --- |
| Hugging Face sentence-transformers | Default embeddings, run in-process | extra `huggingface` |
| Ollama server | Chat/answer generation (embeddings optional) | extra `ollama` + a running server |
| Chroma (`chromadb`) | Local persistent vector store | extra `chroma` |
| pydantic, PyYAML, typer, filelock | Config, YAML, CLI, write lock | core install |

The `local` extra installs the Hugging Face, Ollama and Chroma extras together.
See [integration design](../technical-design/integration-design.md).

## Main building blocks

- **Facade and CLI** (`pilotrag.facade`, `pilotrag.cli`): the public entry points.
- **Bootstrap** (`pilotrag.bootstrap`): the composition root that turns validated
  settings into a wired `Engine`.
- **Pipelines** (`pilotrag.pipelines`): `IngestionService`, `QueryService`,
  `Engine`, `IndexLifecycle`, health validation.
- **Capability packages**: `ingestion`, `embeddings`, `vector_stores`,
  `retrieval`, `generation`, `prompts`, plus `evaluation` and `observability`.
- **Interfaces and core**: protocol contracts, domain types, config, registry,
  errors, ids, fingerprint.

Layer rules: [component diagram](component-diagram.md). Request paths:
[data flow](data-flow.md). Decisions: [ADRs](architecture-decisions/README.md).

## Quality attributes at a glance

Local-first privacy, atomic and compatibility-checked index state, deterministic
ids, replaceable components, typed errors. Details:
[non-functional requirements](../requirements/non-functional-requirements.md).
