"""Generic provider registry with lazy imports and entry-point discovery."""

from __future__ import annotations

import importlib
import importlib.metadata
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from pilotrag.core.exceptions import MissingExtraError, UnknownProviderError

logger = logging.getLogger(__name__)

T = TypeVar("T")

ENTRY_POINT_GROUP_PREFIX = "pilotrag."


@dataclass
class FactoryContext:
    """Dependencies available to factories that need other resolved components."""

    embeddings: Any | None = None
    chat: Any | None = None
    lifecycle: Any | None = None
    telemetry: Any | None = None
    clock: Any | None = None


@dataclass(frozen=True)
class ProviderSpec(Generic[T]):
    """Registration record for one provider or strategy implementation.

    Attributes:
        kind: Registry kind, e.g. ``embeddings`` or ``chunkers``.
        name: Registry key used in configuration.
        factory_path: Import path ``module:attribute`` of the factory callable.
        config_model_path: Import path of the pydantic settings model.
        required_extras: Mapping of module name to pip extra for error hints.
        doc_url: Optional documentation link shown in errors.
    """

    kind: str
    name: str
    factory_path: str
    config_model_path: str
    required_extras: tuple[tuple[str, str], ...] = ()
    doc_url: str = ""


@dataclass
class Registry:
    """Holds specs for one provider kind and resolves them lazily."""

    kind: str
    _specs: dict[str, ProviderSpec[Any]] = field(default_factory=dict)
    _entry_points_loaded: bool = False

    def register(self, spec: ProviderSpec[Any]) -> None:
        """Register a spec, ignoring exact duplicates from builtin + entry points."""
        existing = self._specs.get(spec.name)
        if existing is not None:
            if (
                existing.factory_path == spec.factory_path
                and existing.config_model_path == spec.config_model_path
            ):
                return
            raise ValueError(
                f"A different {self.kind} provider named '{spec.name}' is already registered.",
            )
        self._specs[spec.name] = spec

    def names(self) -> list[str]:
        """Return all registered names including undiscovered entry points."""
        self._load_entry_points()
        return sorted(self._specs)

    def get(self, name: str) -> ProviderSpec[Any]:
        """Return the spec for ``name``, discovering entry points on first miss.

        Raises:
            UnknownProviderError: If no spec is registered under ``name``.
        """
        self._load_entry_points()
        spec = self._specs.get(name)
        if spec is None:
            from pilotrag.core.config_errors import unknown_provider

            raise unknown_provider(self.kind, name, sorted(self._specs))
        return spec

    def _load_entry_points(self) -> None:
        """Register specs advertised through ``pilotrag.<kind>`` entry points."""
        if self._entry_points_loaded:
            return
        self._entry_points_loaded = True
        group = ENTRY_POINT_GROUP_PREFIX + self.kind
        entry_points = importlib.metadata.entry_points(group=group)
        for entry_point in entry_points:
            try:
                spec = entry_point.load()
            except Exception as exc:
                logger.warning(
                    "Skipping %s plugin entry point '%s' (%s): it failed to load (%s).",
                    self.kind,
                    entry_point.name,
                    entry_point.value,
                    type(exc).__name__,
                )
                continue
            if isinstance(spec, ProviderSpec):
                self.register(spec)


class Registries:
    """All provider-kind registries in one place."""

    def __init__(self, kinds: tuple[str, ...]) -> None:
        """Create one registry per kind."""
        self._registries = {kind: Registry(kind) for kind in kinds}

    def get(self, kind: str) -> Registry:
        """Return the registry for ``kind``.

        Raises:
            KeyError: If ``kind`` is not a known registry kind.
        """
        return self._registries[kind]

    def names(self, kind: str) -> list[str]:
        """Return available provider names for ``kind``."""
        return self.get(kind).names()


KINDS = (
    "sources",
    "loaders",
    "chunkers",
    "embeddings",
    "chat_models",
    "vector_stores",
    "retrievers",
    "rerankers",
    "query_rewriters",
)

REGISTRIES = Registries(KINDS)


def _import_attribute(
    path: str,
    required_extras: tuple[tuple[str, str], ...] = (),
) -> Any:
    """Import ``module:attribute`` lazily, translating missing extras.

    Args:
        path: Import path ``module:attribute``.
        required_extras: The owning spec's ``(module, extra)`` hints, consulted
            before the built-in hint table.

    Raises:
        MissingExtraError: If the module (or one of its imports) is missing.
    """
    module_name, _, attribute = path.partition(":")
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        raise missing_extra_error(exc.name or module_name, exc, required_extras) from exc
    return getattr(module, attribute)


def missing_extra_error(
    module_name: str,
    exc: ModuleNotFoundError | None = None,
    required_extras: tuple[tuple[str, str], ...] = (),
) -> MissingExtraError:
    """Build a MissingExtraError suggesting the pip extra for ``module_name``.

    Args:
        module_name: The module that could not be imported.
        exc: The original import failure, quoted when no extra is known.
        required_extras: ``(module, extra)`` pairs from a provider spec; these
            win over the built-in table so third-party plugins get correct hints.
    """
    for candidate, extra in (*required_extras, *_EXTRA_HINTS):
        if module_name == candidate or module_name.startswith(candidate + "."):
            return MissingExtraError(
                f"Optional dependency '{module_name}' is not installed.",
                hint=f"Install it with: pip install pilotrag[{extra}]",
            )
    if exc is None:
        return MissingExtraError(
            f"Optional dependency '{module_name}' is not installed.",
            hint="Install the matching pilotrag extra for this provider.",
        )
    return MissingExtraError(
        f"Optional dependency '{module_name}' is not installed: {exc}",
        hint="Install the matching pilotrag extra for this provider.",
    )


_EXTRA_HINTS: tuple[tuple[str, str], ...] = (
    ("langchain_ollama", "ollama"),
    ("langchain_core", "ollama"),
    ("langchain_chroma", "chroma"),
    ("chromadb", "chroma"),
    ("dotenv", "dotenv"),
    ("sentence_transformers", "huggingface"),
    ("torch", "huggingface"),
)


def resolve(
    kind: str,
    name: str,
    options: dict[str, Any],
) -> tuple[Callable[..., Any], Any]:
    """Resolve a provider/strategy into its factory callable and validated settings.

    Raises:
        UnknownProviderError: If ``name`` is not registered for ``kind``.
        MissingExtraError: If the implementation's dependencies are missing.
    """
    spec = REGISTRIES.get(kind).get(name)
    factory = _import_attribute(spec.factory_path, spec.required_extras)
    config_model = _import_attribute(spec.config_model_path, spec.required_extras)
    try:
        settings = config_model.model_validate(options)
    except Exception as exc:
        from pilotrag.core.config_errors import format_validation_error

        raise UnknownProviderError(
            f"Invalid options for {kind} '{name}':\n{format_validation_error(exc)}",
            hint=spec.doc_url or f"Check the documented options for {kind} '{name}'.",
        ) from exc
    return factory, settings
