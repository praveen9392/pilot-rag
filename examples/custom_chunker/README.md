# Custom chunker example

Shows how to plug a custom chunking strategy into PilotRAG without
touching the library: a `fixed_window` chunker registered into the
chunker registry, selected from `pilotrag.yaml` with
`chunking.strategy: fixed_window`.

## Run it

From this directory:

```powershell
python run_example.py
```

The script registers the custom chunker, then builds the RAG with
PilotRAG's shipped fakes (`pilotrag.testing.fakes`) for embeddings, chat
and the vector store, so it runs fully offline. It prints the ingestion
report (which names the chunker used) and one answer with its sources.

To run the same config against the real local stack instead, remove the
`overrides_components` argument in `run_example.py` and install
`pilotrag[local]` (Hugging Face embeddings, Ollama client, Chroma), have Ollama
running with the chat model pulled, and allow the one-time download of the
Hugging Face embedding model, about 130 MB (see `../markdown_qa/README.md`).

## How registration works

1. `custom_chunker.py` defines `FixedWindowSettings` (a pydantic model
   validating the keys allowed under `chunking:`), the `FixedWindowChunker`
   implementing the `Chunker` port (`name`, `chunk()`, `fingerprint()`),
   and a `create_chunker` factory.
2. `register()` stores a `ProviderSpec` in the `chunkers` registry. The
   spec points at import paths (`module:attribute`), which the registry
   imports lazily when the strategy is first resolved.
3. `pilotrag.yaml` selects it: `chunking: {strategy: fixed_window, ...}`.
   Every other key in the section is validated by `FixedWindowSettings`.

For an out-of-tree package, publish the same spec through the
`pilotrag.chunkers` entry-point group instead of calling `register()`;
see [docs/technical-design/integration-design.md](../../docs/technical-design/integration-design.md#plugin-entry-points).
