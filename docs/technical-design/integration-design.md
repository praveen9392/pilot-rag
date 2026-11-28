# Integration design

How PilotRAG integrates with Hugging Face, Ollama and Chroma, how plugins attach,
and what the install extras mean.

## Install extras

From `pyproject.toml` (core dependencies: pydantic, PyYAML, typer, filelock):

| Extra | Installs | Enables |
| --- | --- | --- |
| `huggingface` | `sentence-transformers>=3,<7` (pulls torch) | `embeddings.provider: huggingface` (default embedder) |
| `ollama` | `langchain-core`, `langchain-ollama` | `llm.provider: ollama`, `embeddings.provider: ollama` |
| `chroma` | `chromadb` | `vector_store.provider: chroma` |
| `local` | `huggingface` + `ollama` + `chroma` | The default local stack (large: pulls torch) |
| `dotenv` | `python-dotenv` | Reserved; PilotRAG does not load `.env` files itself |
| `dev` | `ollama`, `chroma`, `dotenv`, test and lint tooling (no torch; Hugging Face unit tests use a fake module) | Contributors |

Selecting a provider whose extra is missing raises `missing_extra` with the
install command.

## Hugging Face (sentence-transformers)

Default embedder, in-process, no server and no API key.

```yaml
embeddings:
  provider: huggingface
  model: BAAI/bge-small-en-v1.5
```

| Setting | Default | Notes |
| --- | --- | --- |
| `model` | `BAAI/bge-small-en-v1.5` | 384 dimensions, MIT license. Alternative: `sentence-transformers/all-MiniLM-L6-v2` |
| `device` | `null` (auto) | `cpu`, `cuda`, `mps`, ... |
| `normalize` | `true` | L2-normalise vectors (matches cosine distance) |
| `batch_size` | `32` | Texts per encode batch |
| `query_instruction` | `""` | Prefix added to **queries only**, for models that need one |
| `document_instruction` | `""` | Prefix added to documents |
| `cache_dir` | `null` | Model cache directory; otherwise the Hugging Face default |
| `trust_remote_code` | `false` | Keep false unless you trust the model repository |
| `revision` | `null` | Pin a model revision |

Errors: a missing extra gives `missing_extra`; an unknown model or revision gives `config_error`; a download or network failure gives `provider_unavailable` (hint: model id, first run downloads about 130 MB from huggingface.co, `HF_HUB_OFFLINE=1`); an encode failure gives `provider_response`. Building the engine loads the model (the dimension feeds the fingerprint) but makes no embedding call.

Network behaviour: the first run downloads the model into the Hugging Face cache
(location from `HF_HOME`, or `cache_dir`). Afterwards it works offline; set
`HF_HUB_OFFLINE=1` to forbid network access entirely (the model must already be
cached). Changing `model`, `normalize`, `query_instruction`, `document_instruction`, `revision` or provider changes the
index fingerprint; re-ingest ([ADR-0004](../architecture/architecture-decisions/ADR-0004-index-fingerprint-compatibility.md)).

## Ollama

Used for chat (`llm`) and, optionally, embeddings. Requires a running server
(`ollama serve`; the desktop app does this on Windows/macOS) and pulled models
(`ollama pull qwen2.5:0.5b`).

- Client: `langchain-ollama`, created lazily. `base_url` defaults to
  `http://localhost:11434`; `timeout_s` goes through the client kwargs.
- Retries: connection errors, timeouts, 429 and 500/502/503/504 are retried up to
  `max_retries` with jittered backoff (`retry_backoff_s`).
- Error mapping: refused connection to `provider_unavailable` (hint to start
  Ollama), 404 to `provider_response` (hint `ollama pull <model>`), 401/403 to
  `provider_auth`, 429 to `rate_limited`, timeouts to `provider_timeout`.
- Optional credentials for secured gateways: `api_key_env: NAME`; the key is
  resolved from the environment and sent as an `Authorization` header only at
  request time.
- Embeddings via Ollama: the dimension is discovered with one tiny embed request
  at engine build time, unless `dimension:` is set; every response is then checked
  against it.
- Chat generation is not streamed to the caller; the full text is returned in
  `Answer.text` with token usage when reported.

All options: [configuration reference](../development/configuration.md).

## Chroma

- Embedded mode only (`chromadb.PersistentClient(path=...)`); there is no Chroma
  server. One collection per index generation, cosine distance.
- Used directly through `chromadb` (not langchain-chroma).
- Layout, metadata schema and safety: [database design](../architecture/database-design.md).
- Chroma collection names must be valid per Chroma's rules; `vector_store.collection`
  is validated.

## Plugin entry points

Each registry kind has an entry-point group. A plugin publishes a `ProviderSpec`
object under the group; PilotRAG discovers it on first use of that kind and
imports the factory lazily.

| Group | YAML key | Built-ins |
| --- | --- | --- |
| `pilotrag.sources` | `documents` (resolved as `local_directory`) | `local_directory` |
| `pilotrag.loaders` | chosen per file extension in `documents.extensions` | `markdown` |
| `pilotrag.chunkers` | `chunking.strategy` | `recursive_markdown` |
| `pilotrag.embeddings` | `embeddings.provider` | `huggingface`, `ollama` |
| `pilotrag.chat_models` | `llm.provider` | `ollama` |
| `pilotrag.vector_stores` | `vector_store.provider` | `chroma` |
| `pilotrag.retrievers` | `retrieval.strategy` | `dense` |
| `pilotrag.rerankers` | `reranking.strategy` | `none` |
| `pilotrag.query_rewriters` | fixed to `identity` in this release | `identity` |

Built-ins are declared the same way in PilotRAG's own `pyproject.toml`, e.g.
`ollama = "pilotrag.embeddings.providers:EMBEDDINGS_SPEC"`. Entry points that
fail to load are logged as warnings and skipped. A helper `pilotrag.core.registry.missing_extra_error(module, exc=None, required_extras=())` builds the `missing_extra` error for plugin authors; a spec's `required_extras` supplies the pip hints.

### Writing a plugin

A registration is a `ProviderSpec` with two lazily imported paths:
`factory_path` (a callable `(settings, context) -> implementation`; provider
factories receive only `settings`) and `config_model_path` (a pydantic model
validating the section's options, everything except the `provider`/`strategy`
key). Optional `required_extras` gives nicer errors and `doc_url` appears in them.

```python
from pilotrag.core.registry import REGISTRIES, ProviderSpec

REGISTRIES.get("chunkers").register(
    ProviderSpec(
        kind="chunkers",
        name="fixed_window",
        factory_path="my_package.chunkers:create_chunker",
        config_model_path="my_package.chunkers:FixedWindowSettings",
    ),
)
```

Select it in YAML with `chunking: {strategy: fixed_window, size: 400}`. For a
reusable package, expose the spec instead:

```toml
[project.entry-points."pilotrag.chunkers"]
fixed_window = "my_package.chunkers:CHUNKER_SPEC"
```

Registering the exact same spec twice is a no-op; a different spec under an
existing name raises `ValueError`.

#### Example: a custom chunker

Runnable version: [examples/custom_chunker](../../examples/custom_chunker/).

```python
import hashlib
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field

from pilotrag.core.types import ChunkRecord, SourceDocument


class FixedWindowSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    size: int = Field(default=400, ge=1)
    overlap: int = Field(default=0, ge=0)


class FixedWindowChunker:
    name = "fixed_window"

    def __init__(self, settings: FixedWindowSettings) -> None:
        self._settings = settings

    def chunk(self, doc: SourceDocument) -> list[ChunkRecord]:
        step = self._settings.size - self._settings.overlap
        chunks = []
        for ordinal, start in enumerate(range(0, len(doc.text), step)):
            text = doc.text[start : start + self._settings.size]
            if not text.strip():
                continue
            chunks.append(
                ChunkRecord(
                    id=hashlib.sha256(f"{doc.id}:{ordinal}".encode()).hexdigest()[:32],
                    document_id=doc.id,
                    ordinal=ordinal,
                    text=text,
                    relative_path=doc.relative_path,
                    metadata={"heading_path": ""},
                    start_offset=start,
                    end_offset=start + len(text),
                )
            )
        return chunks

    def fingerprint(self) -> Mapping[str, object]:
        return {"name": self.name, "size": self._settings.size, "overlap": self._settings.overlap}


def create_chunker(settings: FixedWindowSettings, context: object = None) -> FixedWindowChunker:
    return FixedWindowChunker(settings)
```

Chunker contract (checked by `ChunkerContract`): unique deterministic ids, chunk
text equals `document.text[start_offset:end_offset]`, all non-whitespace text
covered, stable non-empty `fingerprint()`.

#### Example: a custom embedding provider

An embedder needs `model_id`, `dimension` (may be `None` until the first embed;
PilotRAG then probes once), `embed_documents(texts)` and `embed_query(text)`.
Contract (`EmbeddingModelContract`): one vector per input in order, query and
document dimensions equal, deterministic, not all-zero. Register it with
`REGISTRIES.get("embeddings").register(ProviderSpec(kind="embeddings", ...))` and
select it with `embeddings: {provider: <name>, ...}`; its settings model must
**not** declare `provider`: the registry removes the `provider` key before
validating the section, so declare only the options.

### Component overrides

For tests and embedded use, skip the registry and inject instances. Valid keys:
`source`, `loaders`, `chunker`, `embeddings`, `chat`, `store_factory`,
`retriever`, `reranker`, `query_rewriter`, `prompt_builder`, `telemetry`. An
unknown key raises `ConfigurationError` that lists the valid keys.

```python
from pilotrag import RAG
from pilotrag.testing import FakeChatModel, FakeEmbeddingModel, InMemoryVectorStoreFactory

rag = RAG.from_config(
    "pilotrag.yaml",
    overrides_components={
        "embeddings": FakeEmbeddingModel(dimension=64),
        "chat": FakeChatModel(),
        "store_factory": InMemoryVectorStoreFactory(),
    },
)
```

Overridden components are not resolved from YAML (their sections still feed the
index fingerprint), which makes offline runs fast.

### Testing your implementation

`pilotrag.testing.contracts` provides `ChunkerContract`, `EmbeddingModelContract`,
`VectorStoreContract`, `VectorStoreFactoryContract`, `RetrieverContract`,
`RerankerContract`, `ChatModelContract`, `QueryTransformerContract`,
`PromptBuilderContract` and `DocumentLoaderContract`. Subclass one and provide
its factory methods, for example:

```python
class TestFixedWindowChunker(ChunkerContract):
    def make_chunker(self):
        return FixedWindowChunker(FixedWindowSettings(size=100, overlap=10))

    def make_document(self) -> SourceDocument:
        return SourceDocument(
            id="doc-1", uri="file:///doc.md", relative_path="doc.md",
            text="word " * 250, media_type="text/markdown", content_hash="0" * 64,
        )
```

## Integration boundaries summary

| Boundary | Direction | Protocol |
| --- | --- | --- |
| Markdown folder | read | filesystem, policy-restricted |
| Hugging Face Hub | download once | HTTPS via `huggingface_hub`, cached |
| Ollama | calls | HTTP to `base_url` |
| Chroma | embedded library | local files |
| Host application | in-process | `pilotrag.RAG`, plugins, `Telemetry` |
