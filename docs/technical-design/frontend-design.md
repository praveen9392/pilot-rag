# Frontend design: there is no GUI, the UX is the CLI

PilotRAG has **no web frontend, no desktop UI and no HTTP API**. The user
interfaces are the Python API ([API reference](../api-reference/overview.md))
and the command-line interface described here. The CLI is a thin Typer app
(`src/pilotrag/cli/`) that calls the same `Engine` as `pilotrag.RAG`.

A web UI or service is not planned before Phase 3 (an independent FastAPI
service); see the [roadmap](../index.md#roadmap).

## Commands

Entry point: `pilotrag` (`pilotrag.cli.main:app`). Running it with no arguments
prints help. Shell completion is disabled.

```text
pilotrag [--version] COMMAND [OPTIONS]

pilotrag ingest [--config PATH] [--dry-run]
pilotrag query QUESTION [--config PATH] [--top-k N]
```

| Command / option | Default | Meaning |
| --- | --- | --- |
| `--version` | | Print `pilotrag <version>` and exit 0 (eager, works without a config) |
| `ingest` | | Index the configured documents into the vector store |
| `ingest --config, -c` | `pilotrag.yaml` | YAML configuration file |
| `ingest --dry-run` | off | Plan only: no embedding, no index written |
| `query QUESTION` | required | The question to answer |
| `query --config, -c` | `pilotrag.yaml` | YAML configuration file |
| `query --top-k` | config `retrieval.top_k` | Override the number of retrieved chunks (minimum 1) |

Environment overrides (`PILOTRAG__SECTION__KEY`) apply to CLI runs as well.
The CLI loads the config, configures logging from the `logging` section, builds
the engine and runs the command inside `with engine:`.

`init`, `check`, `doctor` and `serve` are planned for later phases and do not
exist yet.

## Exit codes

From `src/pilotrag/cli/exit_codes.py`:

| Code | Name | When |
| --- | --- | --- |
| 0 | `EXIT_OK` | Success (including an answered query and `insufficient_evidence`) |
| 1 | `EXIT_FAILURE` | A `PilotRAGError` during ingest/query, or an ingestion report with `status: failed` |
| 2 | `EXIT_USAGE_OR_CONFIG` | Missing or invalid configuration (`ConfigurationError`, including unknown provider and missing extra) while loading the config or building the engine |
| 3 | `EXIT_PARTIAL` | Ingestion finished but some files failed (`documents.on_error: skip`) |

Invalid command-line usage (unknown option, missing argument, `--top-k 0`) is
rejected by Typer/Click with its own usage message and exit code 2.
Errors while the engine is built are handled in one place (`_build_engine_or_exit` in
`src/pilotrag/cli/main.py`): a `ConfigurationError` exits with code 2, and any other
`PilotRAGError` (for example Ollama unreachable during the dimension probe, or a
Hugging Face model download failure) is rendered as `Error [code]` / `Hint:` and
exits with code 1, never as a traceback.

## Output format

### Ingestion (stdout)

```text
PilotRAG ingestion
Configuration: pilotrag.yaml
Run id: ddd9988312e04a33a47d233bbd3484e8
Mode: dry run (no index changes)          # only with --dry-run
Documents discovered: 2
Documents processed: 2
Documents skipped: 0
Chunks indexed: 4
Duration: 1.832s
FAILED broken.md: [document_read] ...     # one line per failed file
Status: success                           # success | partial | failed
```

Colours (cyan title, yellow mode, red failures, green/red status) are applied by
Typer when the stream is a terminal.

### Query (stdout)

```text
Every six months.
Sources:
  - pilot.md#Pilot Handbook > Recurrency (score 0.753)
```

For `insufficient_evidence` the answer text is printed followed by
`Status: insufficient evidence (no relevant documents retrieved)` and no source
list. The source line format is `- <document>[#<heading path>][ (score N.NNN)]`.

### Errors (stderr)

```text
Error [<code>]: <message>
Hint: <hint>
```

`Hint:` is omitted when the error has none. Codes:
[troubleshooting](../operations/troubleshooting.md).

### Logs

Logs go to stderr in the format chosen by `logging.format` (`text` or `json`),
so stdout stays clean for piping the answer.

## UX principles

- Zero required flags when `pilotrag.yaml` is in the working directory.
- Every failure explains the cause and the fix.
- Machine-friendly: stable exit codes, answers on stdout, diagnostics on stderr.
- No interactive prompts; nothing is overwritten or deleted without being part
  of an ingest generation swap.
