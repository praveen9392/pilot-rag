# US-009: Validate setup and observe runs

**As** an operator, **I want** a cheap health check and useful logs **so that**
I can diagnose problems without leaking data.

## Acceptance criteria

1. `rag.validate()` returns a `HealthReport` (documents path exists, documents
   found, index present and compatible, differing fingerprint fields) without
   modifying anything (no pointer repair, no store cached).
2. `rag.validate(probe_providers=True)` also sends one tiny embedding request.
3. CLI logging is configurable (`logging.level`, `format: text|json`,
   `redact`); logs go to stderr and never contain chunk text, prompts or secrets.
4. A `Telemetry` implementation passed via `overrides_components["telemetry"]`
   receives `ingest_committed` and `query_answered` events.

See [monitoring](../../operations/monitoring.md).
