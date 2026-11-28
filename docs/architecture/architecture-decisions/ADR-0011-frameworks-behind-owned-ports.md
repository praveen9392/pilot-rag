# ADR-0011: Third-party frameworks confined behind PilotRAG-owned ports

Status: Accepted

## Context

LangChain and Chroma APIs change quickly. Exposing their types as PilotRAG's
public API would couple users to that churn.

## Decision

- PilotRAG owns its public models and ports (`VectorStore`, `EmbeddingModel`,
  `ChatModel`, ...). Framework types never appear in public signatures.
- `langchain*`, `chromadb` and `typer` imports are forbidden outside the
  designated provider modules and the CLI (import-linter contract). The only
  LangChain translation shim is `pilotrag/_langchain.py`.
- Chroma is implemented directly on `chromadb` (langchain-chroma 1.x dropped the
  low-level add/query-by-vector methods the port needs).
- Dependency ranges are pinned in `pyproject.toml` and CI runs minimum and latest
  resolution jobs.
- A library being available in LangChain does not make PilotRAG "support" it;
  support requires tests and documentation here.

## Consequences

- Swapping a framework changes one provider module.
- Core install stays small: pydantic, PyYAML, typer, filelock.
- Some adapter code (error translation, batching) is ours to maintain.
