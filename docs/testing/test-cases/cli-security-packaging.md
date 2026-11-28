# Test cases: CLI, security, architecture, packaging

## CLI (`tests/unit/cli`)

| Test | Verifies |
| --- | --- |
| `TestCli.test_version` | `--version` |
| `test_ingest_with_invalid_config_exits_2`, `test_ingest_missing_config_exits_2` | Config errors give exit code 2 |
| `test_ingest_success_exits_zero` | Exit code 0 |
| `test_ingest_dry_run_flag_reaches_engine` | `--dry-run` wiring |
| `test_ingest_partial_reports_exit_three` | Exit code 3 for partial |
| `test_ingest_engine_error_exits_one` | Exit code 1 on `PilotRAGError` |
| `test_query_success_exits_zero_and_prints_sources` | Output format |
| `test_query_top_k_flag_reaches_engine` | `--top-k` wiring |
| `test_query_insufficient_evidence_prints_status` | Status line |
| `test_query_engine_error_exits_one` | Error exit |
| `TestHealth.test_validate_before_ingest_reports_missing_index`, `test_validate_after_ingest_is_ok` | `validate()` |

## Security (`tests/security`, marker `security`)

| Test | Verifies |
| --- | --- |
| `test_symlink_escape_is_never_discovered_or_indexed` | Symlinks leaving the root are ignored |
| `test_symlink_escape_is_blocked_even_with_follow_symlinks` | `follow_symlinks` cannot escape |
| `test_symlink_target_inside_root_is_allowed_when_following` | Allowed inside the root |
| `test_dotdot_in_documents_path_is_normalized` | Path normalisation |
| `test_ingest_and_query_logs_contain_no_canary` | Canary secret absent from logs |
| `test_deliberate_secret_log_is_redacted` | Redaction filter |
| `test_repr_and_dump_of_settings_are_redacted` | `SecretStr` in `repr`/`model_dump` |
| `test_provider_errors_do_not_contain_canary` | Error messages |
| `test_python_tag_in_config_is_rejected_without_execution`, `test_python_tag_in_frontmatter_is_rejected_without_execution` | `safe_load` |

## Architecture (`tests/architecture`, marker `architecture`)

| Test | Verifies |
| --- | --- |
| `TestImportIsolation.test_core_import_pulls_no_heavy_dependencies` | AC8 |
| `TestPublicApi.test_all_exports_resolve`, `test_version_is_exposed` | Public API |
| `TestDrivingAdaptersAreThin.test_facade_and_cli_import_no_provider_implementations` | Facade and CLI stay thin |
| `TestOpenClosedPlugin.test_plugin_chunker_is_discovered_via_entry_point` | AC7 discovery |
| `test_plugin_chunker_runs_ingest_and_query_through_registry` | Plugin end to end |
| `test_plugin_does_not_reach_into_provider_implementations_or_pipelines` | Plugin isolation |

## Packaging (`tests/packaging`, marker `packaging`)

| Test | Verifies |
| --- | --- |
| `TestWheelMetadata.test_twine_check_accepts_wheel`, `test_check_wheel_contents_accepts_wheel` | Metadata and contents |
| `TestCoreOnlyInstall.*` | Core-only venv: import smoke without heavy deps, console script, fake-provider e2e |
| `TestLocalExtrasInstall.*` | `[local]` venv: extras installed, import smoke, console script, fake-provider e2e |

Also in CI and the release workflow: `scripts/verify_wheel_contents.py`
([deployment process](../../deployment/deployment-process.md)).
