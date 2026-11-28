<!--
  Keep PRs scoped to one logical change. CI stages that must be green before
  merge: lint/types/architecture, test matrix, integration, packaging.
-->

## Summary

<!-- What does this PR change and why? Reference the issue if there is one. -->

## Changes

-

## Validation

<!-- How was this verified? Paste the commands and their results. -->

- [ ] `ruff check .` and `ruff format --check .`
- [ ] `mypy`
- [ ] `lint-imports`
- [ ] `pytest` (default selection)
- [ ] `python -m build && python -m twine check --strict dist/*` (packaging changes only)

## Checklist

- [ ] Tests added/updated for the change
- [ ] No secrets or credentials committed
- [ ] Relevant `docs/` pages updated (see the table in
      `docs/development/development-workflow.md`), including the status in
      `docs/index.md` and an entry under "Unreleased" in
      `docs/releases/release-notes.md` when behavior, config, CLI or the public API changed
- [ ] `docs/api-reference/openapi/config.schema.json` regenerated if `core/config.py` changed
