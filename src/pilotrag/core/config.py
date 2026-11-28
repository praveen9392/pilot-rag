"""Typed configuration models for PilotRAG (config schema version 1)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from pilotrag.core.exceptions import ConfigurationError

SUPPORTED_CONFIG_VERSION = 1

_SECRET_EXTRA_KEYS = frozenset(
    {"api_key", "access_token", "auth_token", "client_secret", "password", "secret", "token"},
)


class ProviderSection(BaseModel):
    """A provider section whose options are validated by the provider's own model."""

    model_config = ConfigDict(extra="allow")

    provider: str

    @model_validator(mode="before")
    @classmethod
    def _wrap_secret_extras(cls, data: Any) -> Any:
        """Wrap secret-named options into SecretStr so repr and dumps stay redacted."""
        if not isinstance(data, dict):
            return data
        return {
            key: cls._as_secret(key, value) if isinstance(value, str) and value else value
            for key, value in data.items()
        }

    @classmethod
    def _as_secret(cls, key: str, value: str) -> SecretStr | str:
        """Return ``value`` as a SecretStr when ``key`` names a secret."""
        if key.lower() in _SECRET_EXTRA_KEYS:
            return SecretStr(value)
        return value


class StrategySection(BaseModel):
    """A strategy section whose options are validated by the strategy's own model."""

    model_config = ConfigDict(extra="allow")

    strategy: str


class DocumentsSettings(BaseModel):
    """Source directory settings and file policy."""

    model_config = ConfigDict(extra="forbid")

    path: str
    extensions: list[str] = Field(default_factory=lambda: [".md"])
    follow_symlinks: bool = False
    include_hidden: bool = False
    max_file_size_mb: float = 5.0
    on_error: Literal["fail", "skip"] = "fail"


class GenerationSettings(BaseModel):
    """Answer generation settings."""

    model_config = ConfigDict(extra="forbid")

    insufficient_evidence_message: str = (
        "I could not find enough information in the documents to answer."
    )
    max_context_chunks: int = Field(default=8, ge=1)


class LoggingSettings(BaseModel):
    """Logging behavior for the CLI; library users configure logging themselves."""

    model_config = ConfigDict(extra="forbid")

    level: str = "INFO"
    format: Literal["text", "json"] = "text"
    redact: bool = True
    log_content: bool = False


class PilotRAGSettings(BaseModel):
    """Root configuration model validated from YAML or a mapping."""

    model_config = ConfigDict(extra="forbid")

    version: int = SUPPORTED_CONFIG_VERSION
    documents: DocumentsSettings
    chunking: StrategySection
    embeddings: ProviderSection
    llm: ProviderSection
    vector_store: ProviderSection
    retrieval: StrategySection = Field(
        default_factory=lambda: StrategySection(strategy="dense"),
    )
    reranking: StrategySection = Field(
        default_factory=lambda: StrategySection(strategy="none"),
    )
    generation: GenerationSettings = Field(default_factory=GenerationSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: int) -> int:
        """Reject unsupported configuration versions with a migration hint."""
        if value != SUPPORTED_CONFIG_VERSION:
            raise ConfigurationError(
                f"Unsupported config version {value}; this release supports "
                f"version {SUPPORTED_CONFIG_VERSION}.",
                hint="Pin the matching pilotrag release or migrate the config.",
            )
        return value
