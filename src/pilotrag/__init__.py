"""PilotRAG: Markdown-first, local-first Retrieval-Augmented Generation."""

import logging

from pilotrag._version import __version__
from pilotrag.core.exceptions import (
    ConfigurationError,
    DocumentReadError,
    IndexIncompatibleError,
    IndexLockedError,
    IndexNotFoundError,
    IngestionError,
    InvalidQueryError,
    MissingCredentialError,
    MissingExtraError,
    NoDocumentsFoundError,
    PilotRAGError,
    ProviderError,
    QueryError,
    RateLimitError,
    UnknownProviderError,
)
from pilotrag.core.types import (
    Answer,
    AnswerStatus,
    IngestionReport,
    SourceReference,
)
from pilotrag.facade import RAG

logging.getLogger(__name__).addHandler(logging.NullHandler())

__all__ = [
    "RAG",
    "Answer",
    "AnswerStatus",
    "ConfigurationError",
    "DocumentReadError",
    "IndexIncompatibleError",
    "IndexLockedError",
    "IndexNotFoundError",
    "IngestionError",
    "IngestionReport",
    "InvalidQueryError",
    "MissingCredentialError",
    "MissingExtraError",
    "NoDocumentsFoundError",
    "PilotRAGError",
    "ProviderError",
    "QueryError",
    "RateLimitError",
    "SourceReference",
    "UnknownProviderError",
    "__version__",
]
