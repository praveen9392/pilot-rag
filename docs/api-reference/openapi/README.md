# OpenAPI / HTTP API

**PilotRAG 0.1.x has no HTTP API**, so there is no OpenAPI document. The
interfaces are the Python API and the CLI, documented in
[../overview.md](../overview.md).

An independent FastAPI service (`pilotrag serve`, with `GET /health`,
`GET /ready` and `POST /api/v1/query`) is a Phase 3 plan item, not implemented.
When it lands, its OpenAPI document belongs in this folder. The intended
response shape is `Answer.model_dump()`.

## `config.schema.json`

[config.schema.json](config.schema.json) is the JSON Schema of the YAML
configuration (`PilotRAGSettings`), generated from the code:

```bash
python -c "import json; from pilotrag.core.config_schema import export_config_schema; print(json.dumps(export_config_schema(), indent=2))" > docs/api-reference/openapi/config.schema.json
```

Limitations: the `embeddings`, `llm`, `vector_store`, `chunking`, `retrieval` and
`reranking` sections are open envelopes (`provider` or `strategy` plus free-form
options validated by the selected implementation), so the schema does not list
provider-specific options. Use the
[configuration reference](../../development/configuration.md) for those.

Regenerate the file whenever `pilotrag/core/config.py` changes.
