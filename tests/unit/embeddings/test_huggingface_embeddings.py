"""Hugging Face embedding adapter tests over a fake ``sentence_transformers`` module.

No model is downloaded and neither sentence-transformers nor torch needs to be
installed: a stand-in module is injected into ``sys.modules``.
"""

from __future__ import annotations

import hashlib
import logging
import sys
import threading
import types
from collections.abc import Callable, Sequence
from typing import Any

import pytest
from pydantic import ValidationError

from pilotrag.core.exceptions import (
    ConfigurationError,
    MissingExtraError,
    ProviderResponseError,
    ProviderUnavailableError,
)
from pilotrag.core.registry import resolve
from pilotrag.embeddings.providers import register as register_builtin_embeddings
from pilotrag.embeddings.providers.huggingface import (
    DEFAULT_MODEL,
    HuggingFaceEmbeddingModel,
    HuggingFaceEmbeddingsSettings,
)

DIMENSION = 8


class FakeArray:
    """Mimics the numpy array returned by ``encode`` (only ``tolist`` is used)."""

    def __init__(self, rows: list[list[float]]) -> None:
        """Store the rows."""
        self._rows = rows

    def tolist(self) -> list[list[float]]:
        """Return the rows as nested python lists."""
        return [list(row) for row in self._rows]


def fake_vector(text: str) -> list[float]:
    """Return a deterministic, non-zero vector derived from ``text``."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return [(byte + 1) / 256.0 for byte in digest[:DIMENSION]]


class FakeSentenceTransformer:
    """Stand-in for ``sentence_transformers.SentenceTransformer``."""

    instances: list[FakeSentenceTransformer] = []
    load_error: Exception | None = None

    def __init__(self, model_name_or_path: str, **kwargs: Any) -> None:
        """Record constructor arguments, or raise the configured load error."""
        if FakeSentenceTransformer.load_error is not None:
            raise FakeSentenceTransformer.load_error
        self.model_name = model_name_or_path
        self.kwargs = kwargs
        self.device = kwargs.get("device") or "cpu"
        self.encode_calls: list[dict[str, Any]] = []
        self.encode_error: Exception | None = None
        FakeSentenceTransformer.instances.append(self)

    def get_sentence_embedding_dimension(self) -> int:
        """Return the fixed fake dimension."""
        return DIMENSION

    def encode(self, sentences: Sequence[str], **kwargs: Any) -> FakeArray:
        """Record the call and return deterministic vectors."""
        if self.encode_error is not None:
            raise self.encode_error
        self.encode_calls.append({"sentences": list(sentences), **kwargs})
        return FakeArray([fake_vector(text) for text in sentences])


@pytest.fixture
def fake_st(monkeypatch: pytest.MonkeyPatch) -> type[FakeSentenceTransformer]:
    """Inject a fake ``sentence_transformers`` module and reset its state."""
    FakeSentenceTransformer.instances = []
    FakeSentenceTransformer.load_error = None
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = FakeSentenceTransformer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return FakeSentenceTransformer


def make_embedder(**overrides: Any) -> HuggingFaceEmbeddingModel:
    """Build an embedder from settings overrides."""
    return HuggingFaceEmbeddingModel(HuggingFaceEmbeddingsSettings(**overrides))


def only_instance(fake: type[FakeSentenceTransformer]) -> FakeSentenceTransformer:
    """Return the single model instance the adapter loaded."""
    assert len(fake.instances) == 1
    return fake.instances[0]


class TestSettings:
    def test_defaults_match_the_documented_contract(self) -> None:
        settings = HuggingFaceEmbeddingsSettings()
        assert settings.provider == "huggingface"
        assert settings.model == DEFAULT_MODEL == "BAAI/bge-small-en-v1.5"
        assert settings.device is None
        assert settings.normalize is True
        assert settings.batch_size == 32
        assert settings.query_instruction == ""
        assert settings.document_instruction == ""
        assert settings.cache_dir is None
        assert settings.trust_remote_code is False
        assert settings.revision is None

    def test_unknown_option_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="base_url"):
            HuggingFaceEmbeddingsSettings(base_url="http://x")  # type: ignore[call-arg]

    @pytest.mark.parametrize("batch_size", [0, -1])
    def test_batch_size_must_be_positive(self, batch_size: int) -> None:
        with pytest.raises(ValidationError):
            HuggingFaceEmbeddingsSettings(batch_size=batch_size)

    def test_wrong_provider_literal_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            HuggingFaceEmbeddingsSettings(provider="ollama")  # type: ignore[arg-type]

    def test_registry_resolves_huggingface_with_defaults(self) -> None:
        register_builtin_embeddings()
        factory, settings = resolve("embeddings", "huggingface", {})
        assert isinstance(settings, HuggingFaceEmbeddingsSettings)
        assert settings.model == DEFAULT_MODEL
        assert isinstance(factory(settings), HuggingFaceEmbeddingModel)


class TestLazyLoading:
    def test_construction_imports_and_loads_nothing(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder()
        assert embedder.model_id == DEFAULT_MODEL
        assert fake_st.instances == []

    def test_dimension_loads_model_without_embedding(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder()
        assert embedder.dimension == DIMENSION
        assert only_instance(fake_st).encode_calls == []

    def test_model_is_loaded_once_across_calls(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder()
        _ = embedder.dimension
        embedder.embed_query("a")
        embedder.embed_documents(["b", "c"])
        assert len(fake_st.instances) == 1

    def test_concurrent_first_use_loads_once(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder()
        threads = [threading.Thread(target=embedder.embed_query, args=("q",)) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len(fake_st.instances) == 1

    def test_constructor_options_are_passed_through(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder(
            model="org/model",
            device="cpu",
            cache_dir="/tmp/hf",
            trust_remote_code=True,
            revision="abc123",
        )
        _ = embedder.dimension
        instance = only_instance(fake_st)
        assert instance.model_name == "org/model"
        assert instance.kwargs == {
            "device": "cpu",
            "cache_folder": "/tmp/hf",
            "trust_remote_code": True,
            "revision": "abc123",
        }

    def test_load_is_logged_at_info_without_content(
        self,
        fake_st: type[FakeSentenceTransformer],
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        embedder = make_embedder()
        with caplog.at_level(logging.INFO, logger="pilotrag.embeddings"):
            embedder.embed_query("secret question text")
        messages = [record.getMessage() for record in caplog.records]
        assert any(DEFAULT_MODEL in message and "cpu" in message for message in messages)
        assert all("secret question text" not in message for message in messages)


class TestEmbedding:
    def test_vectors_are_python_floats(self, fake_st: type[FakeSentenceTransformer]) -> None:
        vectors = make_embedder().embed_documents(["alpha", "beta"])
        assert len(vectors) == 2
        assert all(type(value) is float for vector in vectors for value in vector)
        assert all(len(vector) == DIMENSION for vector in vectors)

    def test_empty_documents_return_empty_without_loading(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        assert make_embedder().embed_documents([]) == []
        assert fake_st.instances == []

    def test_query_instruction_applies_to_queries_only(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder(query_instruction="Represent this for search: ")
        embedder.embed_query("how?")
        embedder.embed_documents(["doc text"])
        calls = only_instance(fake_st).encode_calls
        assert calls[0]["sentences"] == ["Represent this for search: how?"]
        assert calls[1]["sentences"] == ["doc text"]

    def test_document_instruction_applies_to_documents_only(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder(document_instruction="passage: ")
        embedder.embed_documents(["a", "b"])
        embedder.embed_query("q")
        calls = only_instance(fake_st).encode_calls
        assert calls[0]["sentences"] == ["passage: a", "passage: b"]
        assert calls[1]["sentences"] == ["q"]

    @pytest.mark.parametrize("normalize", [True, False])
    def test_normalize_is_passed_through(
        self,
        fake_st: type[FakeSentenceTransformer],
        normalize: bool,
    ) -> None:
        make_embedder(normalize=normalize).embed_query("q")
        assert only_instance(fake_st).encode_calls[0]["normalize_embeddings"] is normalize

    def test_batch_size_is_passed_and_progress_bar_disabled(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        make_embedder(batch_size=7).embed_documents([f"t{i}" for i in range(20)])
        call = only_instance(fake_st).encode_calls[0]
        assert call["batch_size"] == 7
        assert call["show_progress_bar"] is False
        assert len(call["sentences"]) == 20

    def test_encode_failure_maps_to_provider_response_error(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        embedder = make_embedder()
        _ = embedder.dimension
        only_instance(fake_st).encode_error = RuntimeError("CUDA out of memory")
        with pytest.raises(ProviderResponseError, match="CUDA out of memory") as excinfo:
            embedder.embed_query("q")
        assert "device" in excinfo.value.hint

    def test_wrong_vector_count_maps_to_provider_response_error(
        self,
        fake_st: type[FakeSentenceTransformer],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        embedder = make_embedder()
        _ = embedder.dimension
        monkeypatch.setattr(
            only_instance(fake_st),
            "encode",
            lambda sentences, **_: FakeArray([]),
        )
        with pytest.raises(ProviderResponseError, match="0 embeddings for 1"):
            embedder.embed_query("q")

    def test_dimension_learned_from_vectors_when_model_reports_none(
        self,
        fake_st: type[FakeSentenceTransformer],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(FakeSentenceTransformer, "get_sentence_embedding_dimension", None)
        embedder = make_embedder()
        assert embedder.dimension is None
        embedder.embed_query("q")
        assert embedder.dimension == DIMENSION


def _named_error(name: str, base: type[Exception] = Exception) -> Callable[[str], Exception]:
    """Return a constructor for an exception class called ``name`` (like HF hub errors)."""
    return type(name, (base,), {})


class TestErrorTranslation:
    def test_missing_extra_names_the_huggingface_extra(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setitem(sys.modules, "sentence_transformers", None)
        with pytest.raises(MissingExtraError) as excinfo:
            _ = make_embedder().dimension
        assert "pip install pilotrag[huggingface]" in excinfo.value.hint

    def test_unknown_model_maps_to_configuration_error(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        fake_st.load_error = _named_error("RepositoryNotFoundError", OSError)("404 Client Error")
        with pytest.raises(ConfigurationError) as excinfo:
            _ = make_embedder(model="nobody/no-such-model").dimension
        assert "nobody/no-such-model" in str(excinfo.value)
        assert "embeddings.model" in excinfo.value.hint

    def test_invalid_identifier_message_maps_to_configuration_error(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        fake_st.load_error = OSError("bad-id is not a valid model identifier listed on hub")
        with pytest.raises(ConfigurationError):
            _ = make_embedder(model="bad-id").dimension

    def test_no_network_maps_to_unavailable_with_offline_hint(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        fake_st.load_error = OSError("We couldn't connect to 'https://huggingface.co'")
        with pytest.raises(ProviderUnavailableError) as excinfo:
            _ = make_embedder().dimension
        hint = excinfo.value.hint
        assert "HF_HUB_OFFLINE" in hint
        assert DEFAULT_MODEL in hint
        assert "first run downloads" in hint

    def test_hub_error_in_cause_chain_maps_to_unavailable(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        wrapper = ValueError("could not load")
        wrapper.__cause__ = _named_error("LocalEntryNotFoundError")("no cache")
        fake_st.load_error = wrapper
        with pytest.raises(ProviderUnavailableError):
            _ = make_embedder().dimension

    def test_other_load_failure_maps_to_response_error(
        self,
        fake_st: type[FakeSentenceTransformer],
    ) -> None:
        fake_st.load_error = ValueError("unsupported architecture")
        with pytest.raises(ProviderResponseError, match="unsupported architecture"):
            _ = make_embedder().dimension


class TestFingerprintParams:
    """Vector-shaping settings must reach the index fingerprint (regression)."""

    def test_reports_vector_shaping_settings(self) -> None:
        embedder = make_embedder(query_instruction="query: ", normalize=False)
        assert embedder.fingerprint_params() == {
            "normalize": False,
            "query_instruction": "query: ",
            "document_instruction": "",
            "revision": None,
        }

    def test_changed_instruction_makes_fingerprints_incompatible(self) -> None:
        from pilotrag.bootstrap import _embedding_params
        from pilotrag.core.fingerprint import IndexFingerprint

        def fingerprint(embedder: HuggingFaceEmbeddingModel) -> IndexFingerprint:
            return IndexFingerprint(
                embedding_provider="huggingface",
                embedding_model=embedder.model_id,
                embedding_dimension=384,
                embedding_params=_embedding_params(embedder),
                chunker_name="recursive_markdown",
            )

        before = fingerprint(make_embedder())
        after = fingerprint(make_embedder(query_instruction="query: "))
        assert before.differences(after) == ["embedding_params"]

    def test_embedders_without_the_hook_contribute_nothing(self) -> None:
        from pilotrag.bootstrap import _embedding_params

        class PlainEmbedder:
            model_id = "plain"
            dimension = 3

        assert _embedding_params(PlainEmbedder()) == {}  # type: ignore[arg-type]
