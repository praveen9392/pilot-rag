"""Composition root: resolve configuration into a fully wired Engine."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from pilotrag.core.config import PilotRAGSettings, StrategySection
from pilotrag.core.exceptions import ConfigurationError, PilotRAGError
from pilotrag.core.fingerprint import IndexFingerprint
from pilotrag.core.retry import translate_provider_error
from pilotrag.core.runtime_defaults import SystemClock, SystemIdGenerator
from pilotrag.core.secrets import global_secret_registry
from pilotrag.interfaces.chunker import Chunker
from pilotrag.interfaces.document_loader import DocumentLoader
from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.observability.metrics import NoOpTelemetry
from pilotrag.pipelines.index_lifecycle import IndexLifecycle
from pilotrag.pipelines.indexing import IngestionService
from pilotrag.pipelines.query import QueryService
from pilotrag.pipelines.rag import Engine
from pilotrag.prompts.base import DefaultPromptBuilder

logger = logging.getLogger(__name__)

COMPONENT_KEYS = (
    "source",
    "loaders",
    "chunker",
    "embeddings",
    "chat",
    "store_factory",
    "retriever",
    "reranker",
    "query_rewriter",
    "prompt_builder",
    "telemetry",
)


def _register_builtins() -> None:
    """Register all built-in provider and strategy specs (lazy imports)."""
    from pilotrag.embeddings.providers import register as register_embeddings
    from pilotrag.generation.providers import register as register_chat_models
    from pilotrag.ingestion.chunking import register as register_chunkers
    from pilotrag.ingestion.loaders.providers import register as register_loaders
    from pilotrag.ingestion.sources.providers import register as register_sources
    from pilotrag.retrieval import register as register_retrieval
    from pilotrag.retrieval.rerankers import register as register_rerankers
    from pilotrag.vector_stores.providers import register as register_vector_stores

    register_chat_models()
    register_embeddings()
    register_vector_stores()
    register_sources()
    register_loaders()
    register_chunkers()
    register_retrieval()
    register_rerankers()


def build_engine(
    settings: PilotRAGSettings,
    *,
    overrides_components: Mapping[str, Any] | None = None,
) -> Engine:
    """Resolve every provider and strategy and wire the Engine.

    Args:
        settings: Validated configuration.
        overrides_components: Optional ready-made port instances keyed by
            component name (used for testing and custom integrations). Keys
            must be among ``COMPONENT_KEYS``.

    Returns:
        The fully wired engine.

    Raises:
        ConfigurationError: If a required provider or strategy cannot be resolved,
            or ``overrides_components`` contains an unknown key.
        MissingExtraError: If an implementation's dependencies are missing.
    """
    from pilotrag.core.registry import FactoryContext

    _register_builtins()
    overrides = _validated_overrides(overrides_components)

    embeddings = _component(overrides, "embeddings") or _resolve_provider(
        "embeddings",
        settings.embeddings,
    )
    chat = _component(overrides, "chat") or _resolve_provider("chat_models", settings.llm)
    store_factory = _component(overrides, "store_factory") or _resolve_provider(
        "vector_stores",
        settings.vector_store,
    )
    chunker = _component(overrides, "chunker") or _resolve_strategy(
        "chunkers",
        settings.chunking,
    )
    lifecycle = IndexLifecycle(str(_index_path(settings)), store_factory)
    retriever = _component(overrides, "retriever") or _resolve_strategy(
        "retrievers",
        settings.retrieval,
        context=FactoryContext(embeddings=embeddings, lifecycle=lifecycle),
    )
    reranker = _component(overrides, "reranker") or _resolve_strategy(
        "rerankers",
        settings.reranking,
    )
    rewriter = _component(overrides, "query_rewriter") or _resolve_strategy(
        "query_rewriters",
        StrategySection(strategy="identity"),
    )
    prompt_builder = _component(overrides, "prompt_builder") or DefaultPromptBuilder()
    source = _component(overrides, "source") or _resolve_provider(
        "sources",
        _documents_as_provider_section(settings),
    )
    loaders = _component(overrides, "loaders") or _resolve_loaders(settings)
    telemetry = _component(overrides, "telemetry")

    _register_secrets_for_redaction(settings)

    fingerprint = _compute_fingerprint(settings, embeddings, chunker, loaders)
    lifecycle.compute_fingerprint(fingerprint)

    ingestion = IngestionService(
        source=source,
        loaders=loaders,
        chunker=chunker,
        embeddings=embeddings,
        lifecycle=lifecycle,
        fingerprint=fingerprint,
        on_error=settings.documents.on_error,
        embed_batch_size=_embed_batch_size(settings),
    )
    query_service = QueryService(
        rewriter=rewriter,
        retriever=retriever,
        reranker=reranker,
        prompt_builder=prompt_builder,
        chat=chat,
        top_k=_retrieval_top_k(retriever),
        min_score=_retrieval_min_score(retriever),
        max_context_chunks=settings.generation.max_context_chunks,
        insufficient_evidence_message=settings.generation.insufficient_evidence_message,
        clock=SystemClock(),
        id_generator=SystemIdGenerator(),
        telemetry=telemetry if telemetry is not None else NoOpTelemetry(),
    )
    return Engine(
        settings=settings.documents,
        source=source,
        embeddings=embeddings,
        lifecycle=lifecycle,
        ingestion=ingestion,
        query_service=query_service,
        fingerprint=fingerprint,
        telemetry=telemetry,
    )


def _validated_overrides(overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a copy of ``overrides`` after rejecting unknown component keys.

    Raises:
        ConfigurationError: If a key is not one of ``COMPONENT_KEYS``.
    """
    result = dict(overrides or {})
    unknown = sorted(key for key in result if key not in COMPONENT_KEYS)
    if unknown:
        raise ConfigurationError(
            f"Unknown component override key(s): {', '.join(repr(key) for key in unknown)}.",
            hint=f"Valid keys: {', '.join(COMPONENT_KEYS)}.",
        )
    return result


def _component(overrides: Mapping[str, Any], key: str) -> Any | None:
    """Return an explicit component override for ``key``, if any."""
    return overrides.get(key)


def _resolve_provider(kind: str, section: Any) -> Any:
    """Resolve a provider section through the registry."""
    from pilotrag.core.registry import resolve

    options = dict(section.model_dump())
    provider = options.pop("provider")
    factory, typed_settings = resolve(kind, provider, options)
    try:
        return factory(typed_settings)
    except PilotRAGError:
        raise
    except Exception as exc:
        raise translate_provider_error(exc, f"{kind}:{provider}") from exc


def _resolve_strategy(
    kind: str,
    section: StrategySection,
    *,
    context: object = None,
) -> Any:
    """Resolve a strategy section through the registry with an optional context."""
    from pilotrag.core.registry import resolve

    options = dict(section.model_dump())
    factory, typed_settings = resolve(kind, options.pop("strategy"), options)
    try:
        return factory(typed_settings, context)
    except PilotRAGError:
        raise
    except Exception as exc:
        raise translate_provider_error(exc, f"{kind}:{section.strategy}") from exc


def _documents_as_provider_section(settings: PilotRAGSettings) -> Any:
    """Adapt the typed documents settings into a provider section for the registry."""
    return _SimpleSection("local_directory", settings.documents.model_dump())


class _SimpleSection:
    """Minimal provider-section stand-in with a provider key and options."""

    def __init__(self, provider: str, options: dict[str, Any]) -> None:
        """Store the provider name and options."""
        self.provider = provider
        self._options = options

    def model_dump(self) -> dict[str, Any]:
        """Return provider plus options for registry validation."""
        return {"provider": self.provider, **self._options}


def _resolve_loaders(settings: PilotRAGSettings) -> list[DocumentLoader]:
    """Resolve one loader per configured extension via the loader registry."""
    from pilotrag.core.registry import REGISTRIES

    available = REGISTRIES.names("loaders")
    loaders: dict[str, DocumentLoader] = {}
    for extension in settings.documents.extensions:
        normalized = extension.lower()
        resolved = _loader_for_extension(normalized, available)
        if resolved is None:
            raise ConfigurationError(
                f"No loader supports extension '{normalized}'.",
                hint=f"Available loaders cover: {', '.join(available)}.",
            )
        name, loader = resolved
        if name not in loaders:
            loaders[name] = loader
    return list(loaders.values())


def _loader_for_extension(
    extension: str,
    available: list[str],
) -> tuple[str, DocumentLoader] | None:
    """Return the first registered loader instance covering ``extension``."""
    from pilotrag.core.registry import resolve

    for name in available:
        try:
            factory, typed = resolve("loaders", name, {})
            loader = factory(typed)
        except PilotRAGError:
            continue
        if extension in loader.extensions:
            return name, loader
    return None


def _compute_fingerprint(
    settings: PilotRAGSettings,
    embeddings: EmbeddingModel,
    chunker: Chunker,
    loaders: list[DocumentLoader],
) -> IndexFingerprint:
    """Compute the index fingerprint from resolved components."""
    dimension = embeddings.dimension
    if dimension is None:
        dimension = _probe_dimension(embeddings)
    return IndexFingerprint(
        embedding_provider=settings.embeddings.provider,
        embedding_model=embeddings.model_id,
        embedding_dimension=dimension,
        embedding_params=_embedding_params(embeddings),
        chunker_name=chunker.name,
        chunker_params=dict(chunker.fingerprint()),
        reader_names=sorted(loader.name for loader in loaders),
    )


def _embedding_params(embeddings: EmbeddingModel) -> dict[str, Any]:
    """Return vector-shaping settings from an optional ``fingerprint_params()`` hook.

    The hook is optional so existing third-party embedders keep working; without
    it, only provider, model and dimension identify the embedding space.
    """
    hook = getattr(embeddings, "fingerprint_params", None)
    if not callable(hook):
        return {}
    return dict(hook())


def _probe_dimension(embeddings: EmbeddingModel) -> int:
    """Learn the embedding dimension with one tiny request.

    Raises:
        ProviderError: If the provider cannot be reached.
    """
    try:
        embeddings.embed_query("pilotrag dimension probe")
    except PilotRAGError:
        raise
    except Exception as exc:
        raise translate_provider_error(exc, "embeddings") from exc
    if embeddings.dimension is None:
        raise ConfigurationError(
            "Embedding provider did not report a dimension.",
            hint="Check the provider response; the model may not support embeddings.",
        )
    return embeddings.dimension


def _register_secrets_for_redaction(settings: PilotRAGSettings) -> None:
    """Register configured secrets with the global redaction registry.

    Secrets are derived from the validated provider sections only: every
    ``SecretStr`` option (secret-named keys are wrapped on validation) plus the
    value of any environment variable named by an ``api_key_env`` option.
    """
    secrets: list[str] = []
    for section in (settings.embeddings, settings.llm, settings.vector_store):
        secrets.extend(_section_secrets(section.model_dump()))
    global_secret_registry().register(secrets)


def _section_secrets(options: Mapping[str, Any]) -> list[str]:
    """Return the secret values configured in one provider section's options."""
    secrets = [
        value.get_secret_value() for value in options.values() if isinstance(value, SecretStr)
    ]
    env_name = options.get("api_key_env")
    if isinstance(env_name, str) and env_name:
        env_value = os.environ.get(env_name)
        if env_value:
            secrets.append(env_value)
    return secrets


def _embed_batch_size(settings: PilotRAGSettings) -> int:
    """Extract the embedding batch size from provider options when present."""
    options = settings.embeddings.model_dump()
    value = options.get("batch_size")
    return int(value) if isinstance(value, int) and value > 0 else 32


def _retrieval_top_k(retriever: Any) -> int:
    """Read top_k from the resolved retriever settings when available."""
    settings = getattr(retriever, "settings", None)
    value = getattr(settings, "top_k", None)
    return int(value) if value is not None else 5


def _retrieval_min_score(retriever: Any) -> float | None:
    """Read min_score from the resolved retriever settings when available."""
    settings = getattr(retriever, "settings", None)
    value = getattr(settings, "min_score", None)
    return float(value) if value is not None else None


def _index_path(settings: PilotRAGSettings) -> Path:
    """Return the index base path from vector store options."""
    options = settings.vector_store.model_dump()
    return Path(str(options.get("path", "./.pilotrag/index")))
