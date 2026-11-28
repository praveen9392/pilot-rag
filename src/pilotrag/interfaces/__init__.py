"""Interface layer: behavior-free Protocols (ports) implemented by providers.

This package is the single import path for contracts. Plugin authors and
contract tests import from here; capability packages never import each other.
"""

from __future__ import annotations

from pilotrag.interfaces.chunker import Chunker
from pilotrag.interfaces.document_loader import DocumentLoader
from pilotrag.interfaces.document_source import DocumentSource
from pilotrag.interfaces.embeddings import EmbeddingModel
from pilotrag.interfaces.index_layout import CURRENT_FILE, GENERATIONS_DIR, STAGING_PREFIX
from pilotrag.interfaces.llm import ChatModel
from pilotrag.interfaces.progress import ProgressReporter
from pilotrag.interfaces.prompt_builder import PromptBuilder
from pilotrag.interfaces.query_rewriter import QueryTransformer
from pilotrag.interfaces.reranker import Reranker
from pilotrag.interfaces.retriever import Retriever
from pilotrag.interfaces.runtime import Clock, IdGenerator, Telemetry
from pilotrag.interfaces.vector_store import QueryableIndex, VectorStore, VectorStoreFactory

__all__ = [
    "CURRENT_FILE",
    "GENERATIONS_DIR",
    "STAGING_PREFIX",
    "ChatModel",
    "Chunker",
    "Clock",
    "DocumentLoader",
    "DocumentSource",
    "EmbeddingModel",
    "IdGenerator",
    "ProgressReporter",
    "PromptBuilder",
    "QueryTransformer",
    "QueryableIndex",
    "Reranker",
    "Retriever",
    "Telemetry",
    "VectorStore",
    "VectorStoreFactory",
]
