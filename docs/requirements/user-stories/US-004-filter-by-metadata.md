# US-004: Restrict retrieval by metadata

**As** a developer, **I want** to limit retrieval to chunks whose metadata
matches (for example a team named in frontmatter) **so that** answers come from
the right subset of documents.

## Acceptance criteria

1. `rag.query(q, filters=MetadataFilter(equalities={"team": "platform"}))`
   retrieves only chunks from documents whose frontmatter has `team: platform`.
2. Several keys in one filter all apply (AND), including with the Chroma store.
3. Built-in keys (`relative_path`, `document_id`, `heading_path`, ...) can be
   filtered directly.
4. Only equality matching on scalar values (str, int, float, bool) is supported.

The filter is a core value object (`pilotrag.core.types.MetadataFilter`); it is
not re-exported from the package root. Storage layout of the metadata:
[database-design.md](../../architecture/database-design.md#chroma-collection-and-metadata).
