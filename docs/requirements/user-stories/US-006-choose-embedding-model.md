# US-006: Choose an embedding model safely

**As** a developer, **I want** a free local default embedder and the freedom to
change it **so that** I am not locked in, and **I want** the library to stop me
from querying an index built with a different model.

## Acceptance criteria

1. The default embedder is Hugging Face sentence-transformers
   (`provider: huggingface`, model `BAAI/bge-small-en-v1.5`, 384 dimensions);
   it needs no server and no API key.
2. Installing `pilotrag[huggingface]` (or `pilotrag[local]`) is enough; without
   the extra the error is `missing_extra` with the install command.
3. `all-MiniLM-L6-v2` and any other sentence-transformers model can be selected
   with `embeddings.model`; `query_instruction`/`document_instruction` support
   models that need prefixes.
4. Ollama embeddings remain available (`provider: ollama`); setting `dimension`
   skips the startup probe request.
5. Changing provider, model, dimension, embedder parameters (`normalize`, instructions,
   `revision`), chunker or its parameters changes the
   index fingerprint; queries then fail with `index_incompatible` listing the
   differing fields until `pilotrag ingest` is re-run.

See [ADR-0004](../../architecture/architecture-decisions/ADR-0004-index-fingerprint-compatibility.md)
and [ADR-0007](../../architecture/architecture-decisions/ADR-0007-huggingface-default-embedder.md).
