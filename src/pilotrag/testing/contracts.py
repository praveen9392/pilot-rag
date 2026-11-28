"""Reusable contract test suites for every port.

Subclass a suite, implement its abstract factory methods, and pytest runs the
inherited tests against your implementation::

    from pilotrag.testing.contracts import ChunkerContract

    class TestMyChunker(ChunkerContract):
        def make_chunker(self) -> Chunker:
            return MyChunker()

        def make_document(self) -> SourceDocument:
            return SourceDocument(...)

The suites are intentionally pytest-free so they stay importable from any
test runner; only the concrete ``Test*`` subclasses need pytest fixtures.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pilotrag.core.exceptions import PilotRAGError
from pilotrag.core.fingerprint import IndexFingerprint
from pilotrag.core.types import (
    ChatResult,
    ChunkRecord,
    EmbeddedChunk,
    Message,
    MetadataFilter,
    Query,
    RetrievedChunk,
    SourceDocument,
    SourceRef,
)
from pilotrag.interfaces.chunker import Chunker
from pilotrag.interfaces.document_loader import DocumentLoader
from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.interfaces.index_layout import CURRENT_FILE, GENERATIONS_DIR
from pilotrag.interfaces.llm import ChatModel
from pilotrag.interfaces.prompt_builder import PromptBuilder
from pilotrag.interfaces.query_rewriter import QueryTransformer
from pilotrag.interfaces.reranker import Reranker
from pilotrag.interfaces.retriever import Retriever
from pilotrag.interfaces.vector_store import VectorStore, VectorStoreFactory
from pilotrag.pipelines.index_lifecycle import IndexLifecycle, build_index_meta

_CONTRACT_RUN_ID = "contract-run"
_CONTRACT_DOC_ID = "contract-doc"
_CONTRACT_RELATIVE_PATH = "contract-doc.md"


class DocumentLoaderContract:
    """Contract suite for DocumentLoader implementations."""

    def make_reader(self) -> DocumentLoader:
        """Return the reader implementation under test."""
        raise NotImplementedError

    def make_ref(self, tmp_path: Path) -> SourceRef:
        """Create a readable source file and return its SourceRef."""
        raise NotImplementedError

    def test_read_returns_normalized_document(self, tmp_path: Path) -> None:
        """Reading yields a document with text, identity and JSON-safe metadata."""
        document = self.make_reader().read(self.make_ref(tmp_path))
        assert document.text.strip()
        assert document.id
        assert document.content_hash
        assert document.uri
        assert document.relative_path
        for value in document.metadata.values():
            assert isinstance(value, (str, int, float, bool)) or value is None

    def test_read_is_deterministic(self, tmp_path: Path) -> None:
        """Reading the same file twice yields identical id and content hash."""
        reader = self.make_reader()
        ref = self.make_ref(tmp_path)
        first = reader.read(ref)
        second = reader.read(ref)
        assert first.id == second.id
        assert first.content_hash == second.content_hash
        assert first.text == second.text


class ChunkerContract:
    """Contract suite for Chunker implementations."""

    def make_chunker(self) -> Chunker:
        """Return the chunker implementation under test."""
        raise NotImplementedError

    def make_document(self) -> SourceDocument:
        """Return a representative document to split."""
        raise NotImplementedError

    def test_chunk_returns_nonempty_chunks(self) -> None:
        """Chunking a non-empty document yields at least one non-empty chunk."""
        chunks = self.make_chunker().chunk(self.make_document())
        assert chunks
        assert all(chunk.text.strip() for chunk in chunks)

    def test_chunk_ids_are_unique_and_deterministic(self) -> None:
        """Chunk ids are unique and identical across repeated runs."""
        chunker = self.make_chunker()
        document = self.make_document()
        first = chunker.chunk(document)
        second = chunker.chunk(document)
        assert len({chunk.id for chunk in first}) == len(first)
        assert [chunk.id for chunk in first] == [chunk.id for chunk in second]

    def test_chunk_text_matches_offsets(self) -> None:
        """Each chunk's text is exactly the document slice between its offsets."""
        document = self.make_document()
        for chunk in self.make_chunker().chunk(document):
            assert chunk.text == document.text[chunk.start_offset : chunk.end_offset]

    def test_chunks_cover_the_document_text(self) -> None:
        """Every non-whitespace character of the document appears in some chunk."""
        document = self.make_document()
        covered: set[int] = set()
        for chunk in self.make_chunker().chunk(document):
            covered.update(range(chunk.start_offset, chunk.end_offset))
        uncovered = [
            index
            for index, char in enumerate(document.text)
            if not char.isspace() and index not in covered
        ]
        assert not uncovered, f"Uncovered offsets: {uncovered[:10]}"

    def test_fingerprint_is_stable_mapping(self) -> None:
        """The chunker fingerprint is a non-empty, repeatable mapping."""
        chunker = self.make_chunker()
        first = chunker.fingerprint()
        second = chunker.fingerprint()
        assert first
        assert dict(first) == dict(second)
        assert chunker.name


class EmbeddingModelContract:
    """Contract suite for EmbeddingModel implementations."""

    def make_embedder(self) -> EmbeddingModel:
        """Return the embedding model under test."""
        raise NotImplementedError

    def test_embed_documents_returns_one_vector_per_text(self) -> None:
        """Batch embedding preserves order and returns one vector per text."""
        texts = ["alpha bravo", "charlie delta", "echo foxtrot"]
        vectors = self.make_embedder().embed_documents(texts)
        assert len(vectors) == len(texts)
        assert all(len(vector) > 0 for vector in vectors)

    def test_query_and_document_dimensions_match(self) -> None:
        """Query vectors share the dimension of document vectors."""
        embedder = self.make_embedder()
        document_vector = embedder.embed_documents(["alpha bravo"])[0]
        query_vector = embedder.embed_query("alpha bravo")
        assert len(query_vector) == len(document_vector)

    def test_embedding_is_deterministic(self) -> None:
        """The same text embeds to the same vector twice."""
        embedder = self.make_embedder()
        first = embedder.embed_query("deterministic input")
        second = embedder.embed_query("deterministic input")
        assert first == second

    def test_vectors_are_not_all_zero(self) -> None:
        """Embedded vectors contain at least one non-zero component."""
        embedder = self.make_embedder()
        for vector in embedder.embed_documents(["nonzero content"]):
            assert any(component != 0.0 for component in vector)


class VectorStoreContract:
    """Contract suite for VectorStore implementations."""

    def make_factory(self) -> VectorStoreFactory:
        """Return the factory that opens the store under test."""
        raise NotImplementedError

    def make_embedder(self) -> EmbeddingModel:
        """Return an embedder used to vectorize contract texts."""
        raise NotImplementedError

    def make_location(self, tmp_path: Path) -> Path:
        """Return the directory the store persists in."""
        return tmp_path / "store"

    def test_add_then_count(self, tmp_path: Path) -> None:
        """Adding chunks increases the stored count to the number added."""
        store, _ = self._filled_store(tmp_path, ["alpha one", "beta two", "gamma three"])
        assert store.count() == 3

    def test_search_returns_most_relevant_first(self, tmp_path: Path) -> None:
        """Search ranks the closest match first with ascending rank numbers."""
        store, embedder = self._filled_store(
            tmp_path,
            ["the cat sat on the mat", "dogs bark all night", "quarterly revenue report"],
        )
        results = store.search(embedder.embed_query("cat"), 2, None)
        assert len(results) == 2
        assert "cat" in results[0].chunk.text
        assert [item.rank for item in results] == [1, 2]

    def test_search_respects_k(self, tmp_path: Path) -> None:
        """Search returns at most ``k`` results and all items when k exceeds count."""
        store, embedder = self._filled_store(tmp_path, ["alpha one", "beta two"])
        assert len(store.search(embedder.embed_query("alpha"), 1, None)) == 1
        assert len(store.search(embedder.embed_query("alpha"), 10, None)) == 2

    def test_search_filters_by_metadata(self, tmp_path: Path) -> None:
        """Search with an equality filter returns only matching chunks."""
        store, embedder = self._filled_store(
            tmp_path,
            ["cats purr loudly", "dogs bark loudly", "cats chase mice"],
            topics=["cats", "dogs", "cats"],
        )
        filter = MetadataFilter(equalities={"topic": "cats"})
        results = store.search(embedder.embed_query("cats"), 10, filter)
        assert len(results) == 2
        assert all(item.chunk.metadata.get("topic") == "cats" for item in results)

    def test_delete_removes_chunks(self, tmp_path: Path) -> None:
        """Deleted chunks disappear from the count and from search results."""
        store, embedder = self._filled_store(tmp_path, ["alpha one", "beta two"])
        store.delete(["contract-chunk-0"])
        assert store.count() == 1
        remaining = store.search(embedder.embed_query("alpha"), 10, None)
        assert all(item.chunk.id != "contract-chunk-0" for item in remaining)

    def test_persist_and_reopen(self, tmp_path: Path) -> None:
        """A closed store reopens with its data intact."""
        location = self.make_location(tmp_path)
        store, embedder = self._filled_store(tmp_path, ["the cat sat on the mat", "dogs bark"])
        store.close()
        reopened = self.make_factory().open(location, create=False)
        assert reopened.count() == 2
        results = reopened.search(embedder.embed_query("cat"), 1, None)
        assert "cat" in results[0].chunk.text
        reopened.close()

    def _filled_store(
        self,
        tmp_path: Path,
        texts: Sequence[str],
        topics: Sequence[str] | None = None,
    ) -> tuple[VectorStore, EmbeddingModel]:
        """Open a store and fill it with embedded contract chunks."""
        store = self.make_factory().open(self.make_location(tmp_path), create=True)
        embedder = self.make_embedder()
        store.add(_embedded_chunks(embedder, texts, topics))
        return store, embedder


class VectorStoreFactoryContract:
    """Contract suite for VectorStoreFactory generation management."""

    def make_factory(self) -> VectorStoreFactory:
        """Return the factory under test."""
        raise NotImplementedError

    def make_embedder(self) -> EmbeddingModel:
        """Return an embedder used to vectorize contract texts."""
        raise NotImplementedError

    def make_base_location(self, tmp_path: Path) -> Path:
        """Return the base index directory."""
        return tmp_path / "index"

    def test_open_create_returns_empty_store(self, tmp_path: Path) -> None:
        """Opening with create=True yields an empty usable store."""
        factory = self.make_factory()
        store = factory.open(self.make_base_location(tmp_path) / "gen", create=True)
        assert store.count() == 0
        store.close()

    def test_open_missing_index_raises_index_not_found(self, tmp_path: Path) -> None:
        """Opening without create raises the index-not-found PilotRAG error."""
        factory = self.make_factory()
        location = self.make_base_location(tmp_path) / "missing"
        try:
            factory.open(location, create=False)
        except PilotRAGError as exc:
            assert exc.code == "index_not_found"
        else:
            raise AssertionError("Opening a missing index must raise IndexNotFoundError.")

    def test_staging_promote_round_trip(self, tmp_path: Path) -> None:
        """Staged chunks become the active generation with a CURRENT pointer."""
        base = self.make_base_location(tmp_path)
        factory = self.make_factory()
        embedder = self.make_embedder()
        texts = ["alpha one", "beta two"]
        staging = factory.create_staging(base, _CONTRACT_RUN_ID)
        staging.add(_embedded_chunks(embedder, texts))
        staging.close()
        factory.promote(base, _CONTRACT_RUN_ID)
        store = factory.open(base / GENERATIONS_DIR / _CONTRACT_RUN_ID, create=False)
        assert store.count() == len(texts)
        assert (base / CURRENT_FILE).read_text(encoding="utf-8").strip() == _CONTRACT_RUN_ID
        store.close()

    def test_promote_replaces_previous_generation(self, tmp_path: Path) -> None:
        """A second promotion removes the old generation and repoints CURRENT."""
        base = self.make_base_location(tmp_path)
        factory = self.make_factory()
        embedder = self.make_embedder()
        first_store = factory.create_staging(base, "run-1")
        first_store.add(_embedded_chunks(embedder, ["first generation text"]))
        first_store.close()
        factory.promote(base, "run-1")
        reopened = factory.open(base / GENERATIONS_DIR / "run-1", create=False)
        reopened.close()
        second_store = factory.create_staging(base, "run-2")
        second_store.add(_embedded_chunks(embedder, ["second generation text"]))
        second_store.close()
        factory.promote(base, "run-2")
        generations = sorted(child.name for child in (base / GENERATIONS_DIR).iterdir())
        assert generations == ["run-2"]
        assert (base / CURRENT_FILE).read_text(encoding="utf-8").strip() == "run-2"
        active = factory.open(base / GENERATIONS_DIR / "run-2", create=False)
        assert active.count() == 1
        active.close()


class RetrieverContract:
    """Contract suite for Retriever implementations."""

    def make_retriever(
        self,
        embeddings: EmbeddingModel,
        lifecycle: IndexLifecycle,
    ) -> Retriever:
        """Return the retriever wired to the given embedder and index lifecycle."""
        raise NotImplementedError

    def make_store_factory(self) -> VectorStoreFactory:
        """Return the factory used to prepare the contract index."""
        raise NotImplementedError

    def make_embeddings(self) -> EmbeddingModel:
        """Return the embedder used for both indexing and querying."""
        raise NotImplementedError

    def test_retrieve_returns_relevant_chunks_first(self, tmp_path: Path) -> None:
        """The most relevant chunk is ranked first."""
        retriever = self._prepared_retriever(
            tmp_path,
            ["the cat sat on the mat", "dogs bark all night", "quarterly revenue report"],
        )
        results = retriever.retrieve(Query(text="cat"))
        assert results
        assert "cat" in results[0].chunk.text
        assert results[0].rank == 1

    def test_retrieve_respects_top_k(self, tmp_path: Path) -> None:
        """A per-query top_k limits the number of results."""
        retriever = self._prepared_retriever(tmp_path, ["alpha one", "beta two", "gamma three"])
        results = retriever.retrieve(Query(text="alpha", top_k=1))
        assert len(results) == 1

    def test_retrieve_applies_filters(self, tmp_path: Path) -> None:
        """Metadata filters restrict retrieval to matching chunks."""
        retriever = self._prepared_retriever(
            tmp_path,
            ["cats purr loudly", "dogs bark loudly"],
            topics=["cats", "dogs"],
        )
        results = retriever.retrieve(
            Query(text="loudly", filters=MetadataFilter(equalities={"topic": "cats"})),
        )
        assert results
        assert all(item.chunk.metadata.get("topic") == "cats" for item in results)

    def _prepared_retriever(
        self,
        tmp_path: Path,
        texts: Sequence[str],
        topics: Sequence[str] | None = None,
    ) -> Retriever:
        """Build a committed index from ``texts`` and return the retriever under test."""
        factory = self.make_store_factory()
        embeddings = self.make_embeddings()
        base = tmp_path / "index"
        lifecycle = IndexLifecycle(str(base), factory)
        staging = lifecycle.create_staging(_CONTRACT_RUN_ID)
        staging.add(_embedded_chunks(embeddings, texts, topics))
        staging.close()
        lifecycle.commit(
            _CONTRACT_RUN_ID,
            build_index_meta(
                _contract_fingerprint(embeddings),
                _CONTRACT_RUN_ID,
                1,
                len(texts),
                "0.0.0",
            ),
        )
        return self.make_retriever(embeddings, lifecycle)


class RerankerContract:
    """Contract suite for Reranker implementations."""

    def make_reranker(self) -> Reranker:
        """Return the reranker under test."""
        raise NotImplementedError

    def test_rerank_returns_at_most_top_n(self) -> None:
        """Reranking never returns more than ``top_n`` candidates."""
        reranker = self.make_reranker()
        candidates = _ranked_candidates(4)
        results = reranker.rerank(Query(text="anything"), candidates, 2)
        assert len(results) <= 2

    def test_rerank_returns_candidates_unchanged_objects(self) -> None:
        """Reranked items carry chunk ids taken from the candidate list."""
        reranker = self.make_reranker()
        candidates = _ranked_candidates(3)
        results = reranker.rerank(Query(text="anything"), candidates, 3)
        assert {item.chunk.id for item in results} <= {item.chunk.id for item in candidates}

    def test_rerank_preserves_scores(self) -> None:
        """Reranking does not invent or mutate candidate scores."""
        reranker = self.make_reranker()
        candidates = _ranked_candidates(3)
        scores = {item.chunk.id: item.score for item in candidates}
        results = reranker.rerank(Query(text="anything"), candidates, 3)
        assert all(scores[item.chunk.id] == item.score for item in results)


class ChatModelContract:
    """Contract suite for ChatModel implementations."""

    def make_chat(self) -> ChatModel:
        """Return the chat model under test."""
        raise NotImplementedError

    def test_generate_returns_text_and_model_id(self) -> None:
        """Generation returns non-empty text and a model identifier."""
        result = self.make_chat().generate(
            [Message(role="user", content="What is PilotRAG?")],
        )
        assert isinstance(result, ChatResult)
        assert result.text
        assert result.model_id

    def test_generate_accepts_optional_timeout(self) -> None:
        """The timeout keyword is accepted and does not change the result shape."""
        result = self.make_chat().generate(
            [Message(role="user", content="hi")],
            timeout_s=5.0,
        )
        assert result.text


class QueryTransformerContract:
    """Contract suite for QueryTransformer implementations."""

    def make_transformer(self) -> QueryTransformer:
        """Return the query transformer under test."""
        raise NotImplementedError

    def test_transform_returns_at_least_one_variant(self) -> None:
        """Transformation always yields at least one query variant."""
        variants = self.make_transformer().transform(Query(text="original question"))
        assert variants
        assert all(variant.text for variant in variants)


class PromptBuilderContract:
    """Contract suite for PromptBuilder implementations."""

    def make_prompt_builder(self) -> PromptBuilder:
        """Return the prompt builder under test."""
        raise NotImplementedError

    def test_build_returns_system_and_user_messages(self) -> None:
        """The built prompt contains a system and a user message."""
        messages = self.make_prompt_builder().build(
            "What do cats do?",
            _ranked_candidates(1),
        )
        roles = [message.role for message in messages]
        assert "system" in roles
        assert "user" in roles

    def test_build_includes_question_and_context(self) -> None:
        """The user message carries the question and the context text."""
        candidates = _ranked_candidates(1)
        messages = self.make_prompt_builder().build("What do cats do?", candidates)
        user_content = " ".join(m.content for m in messages if m.role == "user")
        assert "What do cats do?" in user_content
        assert candidates[0].chunk.text in user_content


def _contract_fingerprint(embeddings: EmbeddingModel) -> IndexFingerprint:
    """Build a minimal fingerprint for contract-prepared indexes."""
    return IndexFingerprint(
        embedding_provider="contract",
        embedding_model=embeddings.model_id,
        embedding_dimension=embeddings.dimension or 0,
        chunker_name="contract",
        chunker_params={},
        reader_names=[],
    )


def _chunk_records(texts: Sequence[str], topics: Sequence[str] | None) -> list[ChunkRecord]:
    """Build deterministic chunk records for contract fixtures."""
    records: list[ChunkRecord] = []
    for ordinal, text in enumerate(texts):
        metadata: dict[str, object] = {}
        if topics is not None:
            metadata["topic"] = topics[ordinal]
        records.append(
            ChunkRecord(
                id=f"contract-chunk-{ordinal}",
                document_id=_CONTRACT_DOC_ID,
                ordinal=ordinal,
                text=text,
                relative_path=_CONTRACT_RELATIVE_PATH,
                metadata=metadata,
                start_offset=0,
                end_offset=len(text),
            ),
        )
    return records


def _embedded_chunks(
    embedder: EmbeddingModel,
    texts: Sequence[str],
    topics: Sequence[str] | None = None,
) -> list[EmbeddedChunk]:
    """Embed contract texts and pair them with their chunk records."""
    records = _chunk_records(texts, topics)
    vectors = embedder.embed_documents(texts)
    return [
        EmbeddedChunk(chunk=record, vector=vector)
        for record, vector in zip(records, vectors, strict=True)
    ]


def _ranked_candidates(count: int) -> list[RetrievedChunk]:
    """Build a ranked candidate list for reranker and prompt contracts."""
    texts = [f"candidate text number {ordinal}" for ordinal in range(count)]
    return [
        RetrievedChunk(
            chunk=record,
            score=0.9 - ordinal * 0.1,
            retriever_name="dense",
            rank=ordinal + 1,
        )
        for ordinal, record in enumerate(_chunk_records(texts, None))
    ]
