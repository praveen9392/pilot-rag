# Test cases: configuration, registry, providers, evaluation

## Config loader (`tests/unit/core/test_config_loader.py`)

| Test | Verifies |
| --- | --- |
| `test_missing_file_raises_actionable_error` | Missing config file |
| `test_non_mapping_root_is_rejected`, `test_invalid_yaml_is_rejected` | Malformed YAML |
| `test_unknown_top_level_key_is_rejected` | `extra="forbid"` |
| `test_unsupported_version_is_rejected` | Version check with hint |
| `test_every_field_error_is_listed` | AC2: all errors with paths |
| `test_env_override_wins_over_yaml` | `PILOTRAG__*` precedence |
| `test_env_ref_is_resolved`, `test_missing_env_ref_is_rejected` | `${ENV}` references |
| `test_chunk_overlap_validation_is_enforced_at_build` | Provider options validated at engine build |

## Registry (`tests/unit/core/test_registry.py`)

`test_register_and_get`, `test_unknown_name_suggests_close_match`,
`test_missing_module_raises_missing_extra`, `test_resolve_validates_options`.

## Ids and fingerprint (`tests/unit/core/test_ids_and_fusion.py`)

`test_document_id_is_stable`, `test_document_id_differs_by_path`,
`test_chunk_id_is_deterministic`, `test_chunk_id_varies_with_inputs`,
`test_identical_fingerprints_have_no_differences`,
`test_model_change_is_detected`, reciprocal-rank fusion
(`test_items_in_both_lists_rank_higher`, `test_respects_top_n`).

## Retry and error translation (`tests/unit/core/test_retry.py`)

Connection error to `provider_unavailable`, timeout, 404 with the `ollama pull`
hint, 429 to `rate_limited`, 401/403 to `provider_auth`, retryable statuses,
unknown errors, PilotRAG errors pass through; `with_retries`: first-try success,
transient retry until success, rate limit retried, non-transient not retried,
retries exhausted, zero retries.

## Secrets (`tests/unit/core/test_secrets.py`)

Explicit key wins, env variable used, missing env raises
`missing_credential`, no key returns none, redaction registry and filter mask
registered values.

## Ollama clients over mocked HTTP

`tests/unit/embeddings/test_ollama_embeddings.py`: vectors and dimension learned,
batching, connection refused, 404, 429, timeout, transient retry then success,
wrong vector count.
`tests/unit/generation/test_ollama_chat.py`: streamed text, 404, connection
refused, timeout.

Hugging Face provider: `tests/unit/embeddings/test_huggingface_embeddings.py` (fake
module) and `test_huggingface_real_model.py` (marker `huggingface`:
`test_bge_small_embeds_with_expected_dimension_and_ranks_related_text_higher`).
Ollama `dimension`: `test_configured_dimension_is_known_without_any_request`,
`test_inconsistent_batch_dimensions_raise_response_error`,
`test_non_positive_dimension_is_rejected`. Engine build (`tests/unit/core/test_bootstrap.py`):
`test_unknown_override_key_is_rejected_with_valid_keys`,
`test_huggingface_dimension_needs_no_embedding_call`,
`test_ollama_configured_dimension_skips_probe`. Registry:
`test_failed_plugin_load_is_logged_and_skipped`.

## Evaluation (`tests/unit/evaluation/test_metrics.py`)

`TestHitAtK`, `TestReciprocalRank`, `TestEvaluate` (aggregation, MRR average,
empty dataset, query function receives each question),
`TestEvaluateSequence` (alignment, count mismatch raises).
