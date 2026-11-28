# Test cases: query, index lifecycle and Chroma

## Query pipeline (`tests/unit/pipelines/test_query.py`)

| Test | Verifies |
| --- | --- |
| `test_query_returns_answer_with_sources` | `Answer` with `SourceReference`s |
| `test_query_before_ingest_raises_index_not_found` | `index_not_found` |
| `test_fingerprint_mismatch_is_rejected` | `index_incompatible` (AC5) |
| `test_empty_question_is_rejected` | `invalid_query` |
| `test_aquery_matches_query` | Async twin gives the same result |
| `test_index_survives_new_engine_instance` | Persistence across engines |

## End to end with fakes (`tests/e2e/test_e2e_fake.py`)

| Test | Verifies |
| --- | --- |
| `test_ingest_then_new_instance_query_without_reembedding` | AC3: restart, query, no re-embedding (call counter) |
| `test_sources_carry_heading_and_snippet` | Source heading path and snippet |
| `test_no_relevant_documents_skips_llm_and_reports_status` | `insufficient_evidence`, LLM not called |
| `test_custom_insufficient_evidence_message_is_used` | `generation.insufficient_evidence_message` |
| `test_rebuild_replaces_index_and_drops_removed_documents` | Re-ingest replaces the generation |
| `test_failed_rebuild_keeps_old_index_queryable` | Failure leaves the old index |

## Real Chroma (`tests/integration/test_chroma_integration.py`, marker `integration`)

| Test | Verifies |
| --- | --- |
| `TestChromaVectorStoreContract`, `TestChromaFactoryContract` | Store and factory contracts on real Chroma |
| `test_filter_by_user_metadata_key_matches_stored_chunks` | `MetadataFilter` on `doc_*` keys |
| `test_filter_by_relative_path_matches` | Filter on built-in keys |
| `test_data_survives_new_factory_and_store_instances` | Persistence on disk |

## Regression (`tests/regression/test_real_provider_bugs.py`)

| Test | Verifies |
| --- | --- |
| `test_registering_builtins_twice_with_entry_points_does_not_raise` | Registry idempotence |
| `test_embeddings_timeout_goes_through_client_kwargs`, `test_chat_timeout_goes_through_client_kwargs` | Timeout wiring to Ollama clients |
| `test_two_consecutive_ingests_swap_generations_on_real_chroma` (`integration`) | Two real swaps, old generation removed |
| `test_embed_and_chat_round_trip` (`ollama`, skipped without a server) | Real Ollama |

## Contract suites for retrieval (`tests/contract/test_retrieval_contract.py`, `test_vector_store_contract.py`, `test_embedding_contract.py`)

`TestDenseRetrieverContract`, `TestNullRerankerContract`,
`TestIdentityTransformerContract`, `TestDefaultPromptBuilderContract`,
`TestFakeChatModelContract`, `TestFakeEmbedderContract`,
`TestFakeEmbeddingModelContract`, `TestInMemoryVectorStoreContract`,
`TestInMemoryVectorStoreFactoryContract`.

Also covered: `test_two_user_keys_are_combined_with_and` and
`test_two_engines_one_ingests_and_closes_other_still_queries` (Chroma, `integration`),
`test_frontmatter_key_filter_restricts_results` (e2e),
`test_invalidate_defers_close_until_lease_released`,
`test_store_for_query_view_reopens_after_invalidate`,
`test_queries_on_threads_survive_in_process_reingest`,
`test_validate_does_not_repair_pointer_or_open_stores`,
`test_validate_reports_structured_fingerprint_diffs`
(`tests/unit/pipelines/test_index_lifecycle.py`),
`test_long_chunk_is_truncated_with_warning_without_content` (`test_query.py`).
