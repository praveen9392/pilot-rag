# Test cases: ingestion

## Source (`tests/unit/ingestion/test_local_source.py`)

| Test | Verifies |
| --- | --- |
| `test_discovers_markdown_files_sorted` | Deterministic, sorted discovery |
| `test_extension_filter` | Only configured extensions |
| `test_hidden_files_are_skipped_by_default` / `test_hidden_files_included_when_configured` | `include_hidden` policy |
| `test_oversized_files_are_skipped` | `max_file_size_mb` |
| `test_symlink_escape_is_skipped` | Root containment |
| `test_missing_directory_raises` | Actionable error for a missing path |

## Loader (`tests/unit/ingestion/test_markdown_loader.py`)

| Test | Verifies |
| --- | --- |
| `test_reads_body_and_metadata` | Body, title, hash, metadata |
| `test_frontmatter_title_wins_over_h1`, `test_frontmatter_is_stripped_from_body` | Frontmatter handling |
| `test_bom_is_stripped` | UTF-8 BOM tolerance |
| `test_invalid_utf8_raises_document_read_error` | `document_read` |
| `test_unterminated_frontmatter_raises` | Malformed frontmatter |
| `test_empty_file_yields_empty_text` | Empty files |

## Chunker (`tests/unit/ingestion/test_chunker.py`, `tests/contract/test_chunker_contract.py`)

| Test | Verifies |
| --- | --- |
| `test_overlap_must_be_smaller_than_size`, `test_minimum_size_is_enforced` | Settings validation |
| `test_chunks_are_deterministic` | Same input, same ids |
| `test_heading_path_is_tracked` | `heading_path` metadata |
| `test_offsets_cover_the_text` | Offsets and coverage |
| `test_property_no_chunk_exceeds_size` | hypothesis size bound |
| `TestRecursiveMarkdownChunkerContract`, `...LargeContract`, `test_chunker_respects_size_across_settings` | Contract suite across sizes |
| Reader contract: `TestMarkdownLoaderContract` | Loader port contract |

## Ingestion pipeline (`tests/unit/pipelines/test_ingestion.py`)

| Test | Verifies |
| --- | --- |
| `test_ingest_reports_counts_and_persists` | Report counts, persisted index |
| `test_empty_source_raises_actionable_error` | `no_documents` |
| `test_dry_run_does_not_create_index` | `--dry-run` has no side effects |
| `test_failed_reingest_keeps_previous_index_queryable` | Atomic swap (AC4) |
| `test_on_error_skip_reports_partial` | `partial` status and failures |
| `test_on_error_fail_aborts_before_embedding` | No embedding spend on bad corpus |

Also covered: `test_chunker_heading_path_wins_over_frontmatter_key`
(`test_chunker.py`, plus a Hypothesis property test and a timeout-guarded regression
test for long lines), `test_files_without_loader_are_skipped_not_failed` and
`test_dry_run_reports_skipped_too` (`test_ingestion.py`),
`test_ingest_with_skipped_files_is_success_and_shows_count` (`test_cli_happy_path.py`).
Chunker exceptions become per-file `chunking_error` failures that honour `on_error`.
