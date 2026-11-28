# Monitoring and observability

PilotRAG is a library: there is no metrics endpoint, dashboard or log shipper. It
offers logging, a telemetry hook and health validation that a host application
can wire into its own monitoring.

## Logging

All loggers live under the `pilotrag` namespace.

- **As a library**: only a `NullHandler` is installed. Configure logging in your
  application, for example `logging.getLogger("pilotrag").setLevel("INFO")` plus
  your own handlers.
- **From the CLI**: `configure_logging` attaches a stderr handler according to the
  `logging` section of the config:

| Option | Default | Effect |
| --- | --- | --- |
| `level` | `INFO` | Level of the `pilotrag` logger |
| `format` | `text` | `text`: `time level logger message`; `json`: one JSON object per record with `time`, `level`, `logger`, `message` and scalar extras |
| `redact` | `true` | Adds a filter that masks registered secret values (API keys resolved by providers), including in exception text |
| `log_content` | `false` | Reserved guard flag; chunk text and prompts are never logged either way |

Logs go to stderr so stdout stays clean for answers. Log propagation to the root
logger is disabled by the CLI handler setup.

### What is logged

| Event | Level | Fields |
| --- | --- | --- |
| Ingestion started / finished | INFO | `run_id`, `dry_run`, `status`, `documents`, `chunks`, `duration_s` |
| Query answered / answered without evidence | INFO | `run_id`, `sources` / `num_results`, `status` |
| Index pointer repaired from the newest generation | WARNING | generation id |
| Old generation could not be removed | WARNING | path and error |
| Stored chunk with incomplete metadata skipped | WARNING | |
| Symlink escapes, oversized files skipped by the source | warning/debug | paths relative to the root |
| Prompt truncation of an oversized chunk | WARNING | chunk id and lengths only (no content) |
| Plugin entry point failed to load | WARNING | entry point name and error (the plugin is skipped) |

Never logged: document text, prompts, answers, API keys. DEBUG logs carry lengths
and ids only.

## Telemetry hook

`pilotrag.interfaces.Telemetry` has one method, `record(event, **fields)`. The
default is a no-op and PilotRAG sends nothing anywhere. Provide your own through
`overrides_components={"telemetry": my_telemetry}`; the engine records
`ingest_committed` (`run_id`, `chunks`) and `query_answered` (`run_id`, `sources`)
and nothing else.

```python
class PrintTelemetry:
    def record(self, event, **fields):
        print(event, fields)

rag = RAG.from_config("pilotrag.yaml", overrides_components={"telemetry": PrintTelemetry()})
```

Every `Answer` and `IngestionReport` carries a `run_id` you can use to correlate
logs, and `Answer.usage` reports token counts when the chat model returns them.

## Health and validation

`rag.validate(probe_providers=False)` returns a `HealthReport`; it never ingests or
changes the index. It uses `IndexLifecycle.check_index()`: no pointer repair, no store opened or cached.

| Field | Meaning |
| --- | --- |
| `config_valid` | Configuration was accepted |
| `documents_path_exists`, `documents_found` | Source directory and number of discoverable files |
| `index_present` | An index generation is recorded (`validate()` uses `IndexLifecycle.check_index()`, which reads the metadata and does not open the vector store) |
| `index_compatible`, `fingerprint_diffs` | Fingerprint matches the current config, or which fields differ |
| `provider_checks` | With `probe_providers=True`: one embedding request and its outcome |
| `ok` (property) | Config valid, path exists, index present and not incompatible |

```python
report = rag.validate(probe_providers=True)
if not report.ok:
    print(report.model_dump())
```

There is no CLI health command yet (`pilotrag check` and `doctor` are planned).

## Operational checks

- Ingestion success: exit code 0, `Status: success`; investigate 1 and 3.
- Index age and size: inspect `generations/<run_id>/index_meta.json`
  (`created_at`, `counts`, `pilotrag_version`) in the index directory
  ([database design](../architecture/database-design.md#index_metajson)).
- Stale lock after a crash: remove `<index>/.ingest.lock`
  ([troubleshooting](troubleshooting.md#index_locked-another-run-holds-the-lock)).
- Answer quality: use `pilotrag.evaluation` (hit@k, MRR over a labelled set of
  questions and expected files) to track retrieval quality across changes.
