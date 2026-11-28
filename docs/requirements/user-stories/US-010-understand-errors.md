# US-010: Understand and fix errors

**As** a user, **I want** each failure to say what went wrong and how to fix it
**so that** I do not need to read the source.

## Acceptance criteria

1. Every library error derives from `PilotRAGError` and carries a stable `code`
   and an optional `hint`.
2. The CLI prints `Error [code]: message` and `Hint: ...` to stderr.
3. Exit codes distinguish success (0), failure (1), invalid configuration or
   usage (2) and partial success (3).
4. Missing optional dependencies raise `missing_extra` naming the extra to
   install; unknown provider names suggest close matches.

Catalogue: [troubleshooting](../../operations/troubleshooting.md); classes:
[api-reference/overview.md](../../api-reference/overview.md#exceptions).
