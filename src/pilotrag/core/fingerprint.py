"""Index fingerprint model and compatibility comparison."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from pilotrag.core.types import JSONDict

INDEX_SCHEMA_VERSION = 1


class IndexFingerprint(BaseModel):
    """Identity of the configuration that produced an index.

    Queries refuse to run against an index whose fingerprint differs from the
    current configuration, because embeddings and chunk boundaries would be
    inconsistent.
    """

    model_config = ConfigDict(frozen=True)

    schema_version: int = INDEX_SCHEMA_VERSION
    embedding_provider: str
    embedding_model: str
    embedding_dimension: int
    # Settings that change the vectors themselves (e.g. instruction prefixes,
    # normalization); empty for providers that do not report any.
    embedding_params: JSONDict = Field(default_factory=dict)
    chunker_name: str
    chunker_params: JSONDict = Field(default_factory=dict)
    reader_names: list[str] = Field(default_factory=list)

    def differences(self, other: IndexFingerprint) -> list[str]:
        """Return the names of fields that differ between two fingerprints."""
        diffs: list[str] = []
        for name in type(self).model_fields:
            if getattr(self, name) != getattr(other, name):
                diffs.append(name)
        return diffs
