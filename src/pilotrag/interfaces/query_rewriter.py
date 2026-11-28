"""Port for query transformation strategies."""

from __future__ import annotations

from typing import Protocol

from pilotrag.core.types import Query


class QueryTransformer(Protocol):
    """Derives one or more queries from the user's original query."""

    name: str

    def transform(self, query: Query) -> list[Query]:
        """Return the transformed query variants for ``query``."""
        ...
