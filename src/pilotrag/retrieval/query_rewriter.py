"""Identity query transformer (no transformation)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from pilotrag.core.types import Query


class IdentitySettings(BaseModel):
    """Settings for the identity query transformation."""

    model_config = ConfigDict(extra="forbid")

    strategy: Literal["identity"] = "identity"


class IdentityQueryTransformer:
    """Returns the original query unchanged."""

    name = "identity"

    def transform(self, query: Query) -> list[Query]:
        """Return ``query`` as the single transformed variant."""
        return [query]
