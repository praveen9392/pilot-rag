"""Health validation used by the facade, the CLI and later service readiness."""

from __future__ import annotations

import logging
from pathlib import Path

from pydantic import BaseModel

from pilotrag.core.config import DocumentsSettings
from pilotrag.core.exceptions import (
    IndexCorruptedError,
    IndexIncompatibleError,
    IndexNotFoundError,
    PilotRAGError,
)
from pilotrag.interfaces.document_source import DocumentSource
from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.pipelines.index_lifecycle import IndexLifecycle

logger = logging.getLogger(__name__)


class ProviderCheck(BaseModel):
    """Outcome of one provider reachability probe."""

    name: str
    ok: bool
    detail: str = ""


class HealthReport(BaseModel):
    """Aggregated validation outcome for the current configuration and index."""

    config_valid: bool = True
    documents_path_exists: bool = False
    documents_found: int = 0
    index_present: bool = False
    index_compatible: bool | None = None
    fingerprint_diffs: list[str] = []
    provider_checks: list[ProviderCheck] = []

    @property
    def ok(self) -> bool:
        """Return True when no blocking problem was found."""
        return (
            self.config_valid
            and self.documents_path_exists
            and self.index_present
            and self.index_compatible is not False
        )


def validate_setup(
    settings: DocumentsSettings,
    source: DocumentSource,
    lifecycle: IndexLifecycle,
    embeddings: EmbeddingModel,
    *,
    probe_providers: bool = False,
) -> HealthReport:
    """Validate configuration, source, index state and optionally providers.

    The index check is read-only: it never repairs the CURRENT pointer and never
    opens or caches a vector store.

    Raises:
        ConfigurationError: If the configuration itself cannot be validated.
    """
    report = HealthReport()
    report.documents_path_exists = Path(settings.path).is_dir()
    if report.documents_path_exists:
        try:
            report.documents_found = len(list(source.discover()))
        except PilotRAGError as exc:
            logger.debug("Source discovery failed during validation: %s", exc)
    try:
        lifecycle.check_index()
        report.index_present = True
        report.index_compatible = True
    except IndexNotFoundError:
        report.index_present = False
    except IndexIncompatibleError as exc:
        report.index_present = True
        report.index_compatible = False
        report.fingerprint_diffs = list(exc.differences)
    except IndexCorruptedError:
        report.index_present = True
        report.index_compatible = False
    if probe_providers:
        report.provider_checks.append(_probe_embeddings(embeddings))
    return report


def _probe_embeddings(embeddings: EmbeddingModel) -> ProviderCheck:
    """Probe the embedding provider with a tiny request."""
    try:
        embeddings.embed_query("ping")
        return ProviderCheck(name=f"embeddings:{embeddings.model_id}", ok=True)
    except PilotRAGError as exc:
        return ProviderCheck(
            name=f"embeddings:{embeddings.model_id}",
            ok=False,
            detail=str(exc),
        )
