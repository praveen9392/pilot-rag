# Configuration reference

PilotRAG is configured with a versioned YAML file (schema **version 1**),
optionally overridden by environment variables and by Python keyword arguments.
Everything is validated by pydantic models: unknown keys are rejected (for example
`documents.pth: Extra inputs are not permitted`; "did you mean" hints exist only for
unknown provider or strategy names), and validation failures list **every** field
error with its path. Machine-readable envelope schema:
[config.schema.json](../api-reference/openapi/config.schema.json).

```yaml
version: 1

documents:
  path: ./docs
  extensions: [".md"]
  follow_symlinks: false
  include_hidden: false
  max_file_size_mb: 5
  on_error: fail            # fail | skip

chunking:
  strategy: recursive_markdown
  size: 1000
  overlap: 200
  unit: characters

embeddings:
  provider: huggingface
  model: BAAI/bge-small-en-v1.5
  device: null              # null = auto (cpu / cuda / mps)
  normalize: true
  batch_size: 32
  query_instruction: ""
  document_instruction: ""
  cache_dir: null
  trust_remote_code: false
  revision: null

llm:
  provider: ollama
  model: qwen2.5:0.5b
  temperature: 0.0
  timeout_s: 120

vector_store:
  provider: chroma
  path: ./.pilotrag/index
  collection: pilotrag
  distance: cosine

retrieval:
  strategy: dense
  top_k: 5
  min_score: null

reranking:
  strategy: none

generation:
  insufficient_evidence_message: "I could not find enough information in the documents to answer."
  max_context_chunks: 8

logging:
  level: INFO
  format: text              # text | json
  redact: true
  log_content: false
```

Only `documents`, `chunking`, `embeddings`, `llm` and `vector_store` are required;
`version` (default `1`, recommended to set), `retrieval`, `reranking`, `generation`
and `logging` have defaults.

**Relative paths** (`documents.path`, `vector_store.path`) are resolved from the
current working directory, not from the config file's location. Run `pilotrag` from
the project folder, or use absolute paths when you run it from elsewhere (for
example a scheduler such as Windows Task Scheduler or cron: `cd` into the project
folder first, or use absolute paths).

## Precedence

From highest to lowest:

1. Environment variables `PILOTRAG__SECTION__KEY`
2. `overrides` passed to `RAG.from_config(path, overrides={...})` (deep-merged)
3. The YAML file
4. Model defaults

```python
rag = RAG.from_config("pilotrag.yaml", overrides={"retrieval": {"top_k": 3}})
```

### Environment overrides

Any setting can be overridden with a `PILOTRAG__` variable; `__` separates
nesting levels and keys are lower-cased:

```bash
export PILOTRAG__RETRIEVAL__TOP_K=3
export PILOTRAG__EMBEDDINGS__MODEL=sentence-transformers/all-MiniLM-L6-v2
export PILOTRAG__DOCUMENTS__EXTENSIONS='[".md", ".markdown"]'
```

Values are parsed as YAML scalars, so numbers, booleans and lists work. On
Windows PowerShell: `$env:PILOTRAG__RETRIEVAL__TOP_K = "3"`.

### `${ENV}` references

String values may reference environment variables with `${NAME}`:

```yaml
documents:
  path: ${DOCS_DIR}
```

A missing variable is a configuration error
(`Environment variable 'DOCS_DIR' referenced in config is not set.`). Use this for
paths and credential *names*; do not put secrets in YAML (see
[security posture](../architecture/architecture-decisions/ADR-0008-untrusted-context-prompt-policy.md)).

Config files are read with YAML `safe_load` and are limited to 512 KiB. PilotRAG
never loads `.env` files; export variables in your shell or process manager.

## Field reference

### `version`

| | |
| --- | --- |
| Type | `int` |
| Default | `1` |
| Notes | Must be `1`. Another value raises `ConfigurationError` with a migration hint. |

### `documents`: source and file policy

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `path` | `str` | *(required)* | Root directory scanned recursively. Relative paths resolve against the current working directory. |
| `extensions` | `list[str]` | `[".md"]` | Case-insensitive. A registered loader must cover each extension (`.md` and `.markdown` for the built-in loader). |
| `follow_symlinks` | `bool` | `false` | Symlinks are skipped unless enabled; allowed only if the target stays inside `path`. |
| `include_hidden` | `bool` | `false` | Names starting with `.` are skipped unless enabled. |
| `max_file_size_mb` | `float` | `5.0` | Larger files are skipped with a warning. Non-positive values skip every file. |
| `on_error` | `"fail" \| "skip"` | `"fail"` | `fail` aborts the run before any embedding work; `skip` records per-file failures and continues (exit code 3). Applies to read and chunking errors. |

### `chunking`: strategy section

`strategy` selects a registered chunker; the other keys are validated by that
chunker's settings model.

**`recursive_markdown`** (built-in, deterministic, header-aware):

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `size` | `int` | `1000` | Maximum chunk size in characters (minimum 100). |
| `overlap` | `int` | `200` | Character overlap between consecutive chunks; must be smaller than `size` (10-20 percent is a good range). |
| `unit` | `"characters"` | `"characters"` | Fixed for now. |

Splits at ATX headings first (H1-H6 define `heading_path`, for example
`A > B > C`), then recursively on paragraphs and lines. `#` lines inside fenced
code blocks (``` or ~~~) are not headings, and a fenced block is kept whole when it
fits within `size`. Long lines inside oversized blocks are split without hanging.

### `embeddings`: provider section

`provider` selects a registered embedding provider.

**`huggingface`** (default, requires `pilotrag[huggingface]` or `[local]`; runs in
process, no server, no API key):

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `model` | `str` | `BAAI/bge-small-en-v1.5` | Any sentence-transformers model id. Default is 384 dimensions, MIT license. Alternative: `sentence-transformers/all-MiniLM-L6-v2`. |
| `device` | `str \| null` | `null` | `null` = auto-detect; or `cpu`, `cuda`, `mps`, ... |
| `normalize` | `bool` | `true` | L2-normalise embeddings. |
| `batch_size` | `int` | `32` | Texts per encode batch (`>= 1`). |
| `query_instruction` | `str` | `""` | Prefix for **queries only** (some models need one). |
| `document_instruction` | `str` | `""` | Prefix for documents. |
| `cache_dir` | `str \| null` | `null` | Model cache directory; default is the Hugging Face cache (`HF_HOME`). |
| `trust_remote_code` | `bool` | `false` | Allow model-repository code to run; leave false unless you trust the repo. |
| `revision` | `str \| null` | `null` | Pin a model revision (branch, tag or commit). |

The first run downloads the model (about 130 MB); set `HF_HUB_OFFLINE=1` to forbid
network access once it is cached. Building the engine loads the model (the
dimension is needed for the fingerprint) but makes no embedding call. `normalize`,
`query_instruction`, `document_instruction` and `revision` are part of the index
fingerprint (`embedding_params`): changing them requires re-ingesting.

**`ollama`** (requires the `ollama` extra and a running server):

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `model` | `str` | *(required)* | Model name as shown by `ollama list`, e.g. `embeddinggemma:latest`. |
| `base_url` | `str` | `http://localhost:11434` | Point at a remote/gateway Ollama if needed. |
| `dimension` | `int \| null` (`>= 1`) | `null` | Embedding size. When set, the startup probe request is skipped and every response is checked against it (`provider_response` on mismatch). |
| `batch_size` | `int` | `32` | Texts per embedding request (`>= 1`). |
| `keep_alive` | `str \| null` | `null` | Ollama keep-alive, e.g. `"10m"`. |
| `timeout_s` | `float` | `60.0` | Per-request timeout (`> 0`). |
| `max_retries` | `int` | `2` | Retries for transient failures (connection, timeout, 429/5xx). |
| `retry_backoff_s` | `float` | `0.5` | Base for jittered exponential backoff. |
| `api_key` | secret | `null` | Only for secured gateways; prefer `api_key_env`. |
| `api_key_env` | `str \| null` | `null` | Name of the env var holding the key; an unset variable raises `missing_credential`. |

Without `dimension`, the embedding dimension is discovered with one tiny embed
request when the engine is built, so the server must be reachable then.

Changing provider, model, dimension (and, for Hugging Face, normalisation or
instructions) requires re-ingesting: the index fingerprint will otherwise make
queries fail with `index_incompatible`.

### `llm`: provider section

**`ollama`** (requires the `ollama` extra):

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `model` | `str` | *(required)* | Chat model name. |
| `base_url` | `str` | `http://localhost:11434` | As above. |
| `temperature` | `float` | `0.0` | `0.0`-`2.0`; keep `0.0` for reproducible grounded answers. |
| `num_ctx` | `int \| null` | `null` | Ollama context window (`>= 128`); raise it if prompts get truncated. |
| `keep_alive` | `str \| null` | `null` | As above. |
| `timeout_s` | `float` | `120.0` | Per-request timeout. |
| `max_retries` | `int` | `2` | As above. |
| `retry_backoff_s` | `float` | `0.5` | As above. |
| `api_key` / `api_key_env` | as above | `null` | As above. |

### `vector_store`: provider section

**`chroma`** (requires the `chroma` extra):

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `path` | `str` | `./.pilotrag/index` | Index directory (the engine also reads the index location from this option). Keep it outside `documents.path`. |
| `collection` | `str` | `pilotrag` | Chroma collection name; validated: 3-512 characters from `[a-zA-Z0-9._-]`, alphanumeric at both ends. |
| `distance` | `"cosine"` | `"cosine"` | Fixed; scores are `1 - cosine_distance`. |

Directory layout: [database design](../architecture/database-design.md).

### `retrieval`: strategy section

**`dense`** (built-in):

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `top_k` | `int` | `5` | Chunks fetched per query (`>= 1`); per-query override via `rag.query(q, top_k=...)` or `pilotrag query --top-k`. |
| `min_score` | `float \| null` | `null` | Drop chunks scoring below this cosine similarity (`-1.0` to `1.0`). The way to get `insufficient_evidence` when only weak matches exist (with the default `null`, any non-empty index returns `top_k` chunks and the model decides from the prompt; try `0.5` and tune per model). |

### `reranking`: strategy section

**`none`** (built-in): passes candidates through unchanged. Custom rerankers plug
in through the registry ([integration design](../technical-design/integration-design.md#plugin-entry-points)).

### `generation`

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `insufficient_evidence_message` | `str` | `"I could not find enough information in the documents to answer."` | Returned as `Answer.text` when nothing is retrieved or everything is below `retrieval.min_score`; the LLM is not called. |
| `max_context_chunks` | `int` | `8` | Upper bound on chunks placed in the prompt (`>= 1`). Each chunk is truncated to 2400 characters in the prompt, with a warning logged when that happens. |

### `logging`

CLI logging only. As a library, PilotRAG installs a `NullHandler` and you
configure the `pilotrag` logger yourself ([monitoring](../operations/monitoring.md)).

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `level` | `str` | `INFO` | Standard level names. |
| `format` | `"text" \| "json"` | `text` | `json` emits one JSON object per record. |
| `redact` | `bool` | `true` | Mask registered secret values in log output. |
| `log_content` | `bool` | `false` | Reserved guard flag; content (prompts, chunks) is never logged. |

## Programmatic configuration

```python
from pilotrag import RAG
from pilotrag.core.config import PilotRAGSettings

settings = PilotRAGSettings.model_validate(
    {
        "version": 1,
        "documents": {"path": "./docs"},
        "chunking": {"strategy": "recursive_markdown", "size": 1000, "overlap": 200},
        "embeddings": {"provider": "huggingface", "model": "BAAI/bge-small-en-v1.5"},
        "llm": {"provider": "ollama", "model": "qwen2.5:0.5b"},
        "vector_store": {"provider": "chroma", "path": "./.pilotrag/index"},
    },
)
rag = RAG.from_settings(settings)
```

`RAG.from_mapping({...})` accepts the same raw shape without a YAML file; both
accept `overrides_components={...}` to inject ready-made component instances
([integration design](../technical-design/integration-design.md#component-overrides)).

## JSON schema

```python
from pilotrag.core.config_schema import export_config_schema

schema = export_config_schema()  # JSON-schema dict for PilotRAGSettings
```

Provider and strategy sections are open envelopes (`provider`/`strategy` plus
free-form options validated by the selected implementation), so the schema
describes the section structure, not each provider's options; use the tables above
for those. The generated file is [config.schema.json](../api-reference/openapi/config.schema.json).
