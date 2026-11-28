"""Typed exception hierarchy with stable string codes and actionable hints."""

from __future__ import annotations


class PilotRAGError(Exception):
    """Base class for all PilotRAG errors.

    Attributes:
        code: Stable string identifier used by CLI/API error mapping.
        hint: Optional actionable advice shown to users.
    """

    code: str = "pilotrag_error"

    def __init__(self, message: str, *, hint: str = "") -> None:
        """Create the error with a message and optional fix hint."""
        super().__init__(message)
        self.hint = hint


class ConfigurationError(PilotRAGError):
    """Raised when configuration is missing, invalid or contradictory."""

    code = "config_error"


class MissingExtraError(ConfigurationError):
    """Raised when an optional dependency group is not installed."""

    code = "missing_extra"


class UnknownProviderError(ConfigurationError):
    """Raised when a configured provider or strategy name is not registered."""

    code = "unknown_provider"


class MissingCredentialError(ConfigurationError):
    """Raised when a required credential is not available."""

    code = "missing_credential"


class IngestionError(PilotRAGError):
    """Raised when an ingestion run cannot be completed."""

    code = "ingestion_error"


class NoDocumentsFoundError(IngestionError):
    """Raised when the configured source contains no supported documents."""

    code = "no_documents"


class DocumentReadError(IngestionError):
    """Raised when a single document cannot be read or decoded."""

    code = "document_read"


class IndexLockedError(IngestionError):
    """Raised when another process holds the ingestion lock."""

    code = "index_locked"


class IndexStateError(PilotRAGError):
    """Raised when the persisted index is missing or unusable."""

    code = "index_state"


class IndexNotFoundError(IndexStateError):
    """Raised when no index has been ingested yet."""

    code = "index_not_found"


class IndexIncompatibleError(IndexStateError):
    """Raised when the index fingerprint does not match current configuration.

    Attributes:
        differences: Names of the fingerprint fields that differ, so callers
            (e.g. health reports) never have to parse the message text.
    """

    code = "index_incompatible"

    def __init__(
        self,
        message: str,
        *,
        hint: str = "",
        differences: list[str] | None = None,
    ) -> None:
        """Create the error with the differing fingerprint field names."""
        super().__init__(message, hint=hint)
        self.differences = list(differences or [])


class IndexCorruptedError(IndexStateError):
    """Raised when index metadata is missing or unreadable."""

    code = "index_corrupted"


class ProviderError(PilotRAGError):
    """Base class for errors raised by model and store providers.

    Attributes:
        status_code: HTTP status reported by the provider, when known, so retry
            decisions never depend on parsing the message text.
    """

    code = "provider_error"

    def __init__(
        self,
        message: str,
        *,
        hint: str = "",
        status_code: int | None = None,
    ) -> None:
        """Create the error with an optional provider HTTP status code."""
        super().__init__(message, hint=hint)
        self.status_code = status_code


class ProviderUnavailableError(ProviderError):
    """Raised when a provider endpoint cannot be reached."""

    code = "provider_unavailable"


class ProviderTimeoutError(ProviderError):
    """Raised when a provider call exceeds its timeout."""

    code = "provider_timeout"


class ProviderAuthError(ProviderError):
    """Raised when a provider rejects the supplied credentials."""

    code = "provider_auth"


class RateLimitError(ProviderError):
    """Raised when a provider signals rate limiting."""

    code = "rate_limited"


class ProviderResponseError(ProviderError):
    """Raised when a provider returns an unexpected or failed response."""

    code = "provider_response"


class QueryError(PilotRAGError):
    """Raised when a query cannot be executed."""

    code = "query_error"


class InvalidQueryError(QueryError):
    """Raised when the query text is empty or exceeds limits."""

    code = "invalid_query"
