"""Hugging Face embedding model adapter backed by sentence-transformers.

Runs locally and free: weights are downloaded from the Hugging Face Hub on the
first run and cached, after which no network access is needed. No API key.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pilotrag.core.exceptions import (
    ConfigurationError,
    PilotRAGError,
    ProviderResponseError,
    ProviderUnavailableError,
)
from pilotrag.core.registry import missing_extra_error

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
_EXTRA_MODULES = (("sentence_transformers", "huggingface"), ("torch", "huggingface"))
_MODEL_NOT_FOUND_MARKERS = (
    "RepositoryNotFoundError",
    "RevisionNotFoundError",
    "GatedRepoError",
)
_NETWORK_MARKERS = (
    "LocalEntryNotFoundError",
    "OfflineModeIsEnabled",
    "ConnectionError",
    "Timeout",
    "HfHubHTTPError",
)


class HuggingFaceEmbeddingsSettings(BaseModel):
    """Settings for the local Hugging Face (sentence-transformers) embedding provider."""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["huggingface"] = "huggingface"
    model: str = Field(
        default=DEFAULT_MODEL,
        min_length=1,
        description="Hugging Face Hub model id or local path of a sentence-transformers model.",
    )
    device: str | None = Field(
        default=None,
        description="Torch device such as 'cpu', 'cuda' or 'mps'; None selects automatically.",
    )
    normalize: bool = Field(
        default=True,
        description="L2-normalize vectors (recommended: the vector store uses cosine distance).",
    )
    batch_size: int = Field(default=32, ge=1)
    query_instruction: str = Field(
        default="",
        description="Prefix prepended to queries only (e.g. BGE/E5 retrieval instructions).",
    )
    document_instruction: str = Field(
        default="",
        description="Prefix prepended to documents only.",
    )
    cache_dir: str | None = Field(
        default=None,
        description="Directory for downloaded weights (default: the Hugging Face cache).",
    )
    trust_remote_code: bool = Field(
        default=False,
        description="Allow models that execute custom code from the Hub (security-sensitive).",
    )
    revision: str | None = Field(
        default=None,
        description="Pin a model branch, tag or commit for reproducible indexes.",
    )


class HuggingFaceEmbeddingModel:
    """Embeds text locally with a sentence-transformers model.

    The ``sentence_transformers`` import and the model load are deferred until
    first use (reading ``dimension`` or embedding) and guarded by a lock, so
    construction is cheap and concurrent first calls load the model once.
    """

    def __init__(self, settings: HuggingFaceEmbeddingsSettings) -> None:
        """Store settings; the model is loaded lazily."""
        self._settings = settings
        self._model: Any | None = None
        self._dimension: int | None = None
        self._lock = threading.Lock()

    @property
    def model_id(self) -> str:
        """Return the configured model identifier."""
        return self._settings.model

    @property
    def dimension(self) -> int | None:
        """Return the embedding dimension, loading the model (no embedding call) if needed."""
        if self._dimension is None:
            self._model_instance()
        return self._dimension

    def fingerprint_params(self) -> dict[str, str | bool | None]:
        """Return settings that change the vectors, for the index fingerprint.

        Changing any of these without re-ingesting would silently mix
        incompatible vectors, so the fingerprint check must catch them.
        """
        return {
            "normalize": self._settings.normalize,
            "query_instruction": self._settings.query_instruction,
            "document_instruction": self._settings.document_instruction,
            "revision": self._settings.revision,
        }

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed document texts, prefixed with ``document_instruction`` when set."""
        if not texts:
            return []
        prefix = self._settings.document_instruction
        return self._encode([prefix + text for text in texts])

    def embed_query(self, text: str) -> list[float]:
        """Embed one query text, prefixed with ``query_instruction`` when set."""
        return self._encode([self._settings.query_instruction + text])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        """Encode one list of texts into python-float vectors.

        Raises:
            ProviderResponseError: If encoding fails or returns the wrong shape.
        """
        model = self._model_instance()
        try:
            raw = model.encode(
                texts,
                batch_size=self._settings.batch_size,
                normalize_embeddings=self._settings.normalize,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except Exception as exc:
            raise ProviderResponseError(
                f"Hugging Face model '{self._settings.model}' failed to embed "
                f"{len(texts)} text(s): {type(exc).__name__}: {exc}",
                hint="Check the 'device' setting and available memory; try device: cpu.",
            ) from exc
        rows = raw.tolist() if hasattr(raw, "tolist") else raw
        vectors = [[float(value) for value in row] for row in rows]
        if len(vectors) != len(texts):
            raise ProviderResponseError(
                f"Hugging Face model '{self._settings.model}' returned {len(vectors)} "
                f"embeddings for {len(texts)} inputs.",
            )
        if self._dimension is None and vectors:
            self._dimension = len(vectors[0])
        return vectors

    def _model_instance(self) -> Any:
        """Load the sentence-transformers model once, thread-safely."""
        with self._lock:
            if self._model is None:
                self._model = self._load_model()
                self._dimension = self._dimension or _model_dimension(self._model)
            return self._model

    def _load_model(self) -> Any:
        """Import sentence-transformers and load the configured model.

        Raises:
            MissingExtraError: If the ``huggingface`` extra is not installed.
            ConfigurationError: If the model id or revision does not exist.
            ProviderUnavailableError: If the weights cannot be downloaded.
        """
        try:
            from sentence_transformers import SentenceTransformer
        except ModuleNotFoundError as exc:
            raise missing_extra_error(
                exc.name or "sentence_transformers", exc, _EXTRA_MODULES
            ) from exc
        settings = self._settings
        try:
            model = SentenceTransformer(
                settings.model,
                device=settings.device,
                cache_folder=settings.cache_dir,
                trust_remote_code=settings.trust_remote_code,
                revision=settings.revision,
            )
        except PilotRAGError:
            raise
        except Exception as exc:
            raise _load_error(settings.model, exc) from exc
        logger.info(
            "Loaded Hugging Face embedding model %s on device %s",
            settings.model,
            getattr(model, "device", settings.device or "auto"),
        )
        return model


def _model_dimension(model: Any) -> int | None:
    """Return the model's output dimension without running an embedding."""
    # sentence-transformers >= 5 names it get_embedding_dimension; older releases
    # only have get_sentence_embedding_dimension.
    getter = getattr(model, "get_embedding_dimension", None)
    if getter is None:
        getter = getattr(model, "get_sentence_embedding_dimension", None)
    value = getter() if callable(getter) else None
    return int(value) if isinstance(value, int) and value > 0 else None


def _load_error(model_id: str, exc: Exception) -> PilotRAGError:
    """Translate a model-load failure into an actionable PilotRAG error."""
    names = _exception_names(exc)
    text = str(exc)
    download_hint = (
        f"The first run downloads '{model_id}' from huggingface.co and caches it; later "
        "runs work offline. Check network access (or proxy settings), or pre-download the "
        "model and set HF_HUB_OFFLINE=1 to use only the local cache."
    )
    if any(marker in names for marker in _MODEL_NOT_FOUND_MARKERS) or (
        "not a valid model identifier" in text or "Repository Not Found" in text
    ):
        return ConfigurationError(
            f"Hugging Face model '{model_id}' was not found: {type(exc).__name__}.",
            hint=(
                "Check embeddings.model (and revision) against huggingface.co, e.g. "
                f"'{DEFAULT_MODEL}'. Private or gated models need `huggingface-cli login`."
            ),
        )
    if isinstance(exc, (OSError, ConnectionError)) or any(
        any(marker in name for marker in _NETWORK_MARKERS) for name in names
    ):
        return ProviderUnavailableError(
            f"Hugging Face model '{model_id}' could not be loaded: {type(exc).__name__}: {exc}",
            hint=download_hint,
        )
    return ProviderResponseError(
        f"Hugging Face model '{model_id}' failed to load: {type(exc).__name__}: {exc}",
        hint=download_hint,
    )


def _exception_names(exc: BaseException) -> set[str]:
    """Return class names across ``exc``'s MRO and its cause/context chain."""
    names: set[str] = set()
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        names.update(cls.__name__ for cls in type(current).__mro__)
        current = current.__cause__ or current.__context__
    return names
