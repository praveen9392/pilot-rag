"""Deterministic, header-aware recursive character chunker for Markdown."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pilotrag.core.exceptions import ConfigurationError
from pilotrag.core.ids import chunk_id, fingerprint_digest
from pilotrag.core.types import ChunkRecord, SourceDocument

_MIN_CHUNK_SIZE = 100
_HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.*)$")
_SEPARATORS: tuple[str, ...] = ("\n\n", "\n", ". ", " ", "")
_FENCE_PATTERN = re.compile(r"^(```|~~~)")


class RecursiveMarkdownSettings(BaseModel):
    """Settings for the recursive Markdown chunker (character units)."""

    model_config = ConfigDict(extra="forbid")

    size: int = Field(default=1000, ge=_MIN_CHUNK_SIZE)
    overlap: int = Field(default=200, ge=0)
    unit: Literal["characters"] = "characters"

    @model_validator(mode="after")
    def _validate_overlap(self) -> RecursiveMarkdownSettings:
        """Reject overlap >= size with an actionable message."""
        if self.overlap >= self.size:
            raise ConfigurationError(
                f"chunking.overlap ({self.overlap}) must be smaller than "
                f"chunking.size ({self.size}).",
                hint="Use overlap of about 10-20% of size.",
            )
        return self


class RecursiveMarkdownChunker:
    """Splits documents by headings, then recursively by character separators."""

    name = "recursive_markdown"

    def __init__(self, settings: RecursiveMarkdownSettings) -> None:
        """Store validated settings."""
        self._settings = settings

    def chunk(self, doc: SourceDocument) -> list[ChunkRecord]:
        """Split ``doc`` into deterministic chunks with heading paths and offsets."""
        fingerprint = self._fingerprint_string()
        document_metadata = _document_metadata(doc)
        records: list[ChunkRecord] = []
        for ordinal, (heading_path, start, end) in enumerate(
            self._split_document(doc.text),
        ):
            text = doc.text[start:end]
            records.append(
                ChunkRecord(
                    id=chunk_id(doc.id, ordinal, fingerprint, text),
                    document_id=doc.id,
                    ordinal=ordinal,
                    text=text,
                    relative_path=doc.relative_path,
                    metadata={
                        **document_metadata,
                        "heading_path": heading_path,
                        "title": doc.metadata.get("title"),
                    },
                    start_offset=start,
                    end_offset=end,
                ),
            )
        return records

    def fingerprint(self) -> Mapping[str, object]:
        """Return the parameters that identify this chunker's output."""
        return {
            "name": self.name,
            "size": self._settings.size,
            "overlap": self._settings.overlap,
            "unit": self._settings.unit,
        }

    def _fingerprint_string(self) -> str:
        """Return a stable digest string used in chunk id computation."""
        params = self.fingerprint()
        return fingerprint_digest({key: str(value) for key, value in params.items()})

    def _split_document(self, text: str) -> list[tuple[str, int, int]]:
        """Return (heading_path, start, end) spans for every chunk."""
        spans: list[tuple[str, int, int]] = []
        for heading_path, section_start, section_end in _header_sections(text):
            for start, end in _split_section(
                text,
                section_start,
                section_end,
                self._settings.size,
                self._settings.overlap,
            ):
                spans.append((heading_path, start, end))
        return spans


def _document_metadata(doc: SourceDocument) -> dict[str, str | int | float | bool]:
    """Return the document's scalar metadata (frontmatter etc.) to copy onto chunks.

    ``None`` values are dropped. Chunker-owned keys (``heading_path``) are set by
    the caller after this mapping, so they win over same-named frontmatter keys.
    """
    return {
        key: value
        for key, value in doc.metadata.items()
        if isinstance(value, (str, int, float, bool))
    }


def _header_sections(text: str) -> list[tuple[str, int, int]]:
    """Split text into (heading_path, start, end) sections at ATX headings.

    Lines inside fenced code blocks are never headings: shell snippets are full
    of ``# comment`` lines that would otherwise produce wrong heading paths and
    cut the code block in half. An unclosed fence runs to the end of the
    document, as in CommonMark.
    """
    sections: list[tuple[str, int, int]] = []
    stack: list[tuple[int, str]] = []
    section_start = 0
    heading_path = ""
    offset = 0
    fence_marker = ""
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        fence_match = _FENCE_PATTERN.match(stripped)
        if fence_marker:
            if stripped.startswith(fence_marker):
                fence_marker = ""
            offset += len(line)
            continue
        if fence_match:
            fence_marker = fence_match.group(1)
            offset += len(line)
            continue
        match = _HEADING_PATTERN.match(line)
        if match:
            if offset > section_start:
                sections.append((heading_path, section_start, offset))
            level = len(match.group(1))
            title = match.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            heading_path = " > ".join(title for _, title in stack)
            section_start = offset
        offset += len(line)
    if offset > section_start:
        sections.append((heading_path, section_start, offset))
    if not sections:
        sections.append(("", 0, len(text)))
    return sections


def _split_section(
    text: str,
    start: int,
    end: int,
    size: int,
    overlap: int,
) -> list[tuple[int, int]]:
    """Recursively split one section into (start, end) spans of at most ``size``."""
    pieces = _atomic_pieces(text, start, end)
    return _pack_pieces(text, pieces, size, overlap)


def _atomic_pieces(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Split a section into paragraph/line pieces, keeping code fences atomic."""
    pieces: list[tuple[int, int]] = []
    piece_start = start
    in_fence = False
    fence_marker = ""
    offset = start
    while offset < end:
        line_end = text.find("\n", offset)
        line_end = end if line_end == -1 or line_end >= end else line_end + 1
        line = text[offset:line_end]
        fence_match = _FENCE_PATTERN.match(line.strip())
        if fence_match:
            if not in_fence:
                in_fence = True
                fence_marker = fence_match.group(1)[:3]
            elif line.strip().startswith(fence_marker):
                in_fence = False
                pieces.append((piece_start, line_end))
                piece_start = line_end
                offset = line_end
                continue
        elif not in_fence and line.strip() == "":
            if offset > piece_start:
                pieces.append((piece_start, offset))
            piece_start = line_end
        offset = line_end
    if end > piece_start:
        pieces.append((piece_start, end))
    return [(s, e) for s, e in pieces if text[s:e].strip()]


def _pack_pieces(
    text: str,
    pieces: list[tuple[int, int]],
    size: int,
    overlap: int,
) -> list[tuple[int, int]]:
    """Greedily pack atomic pieces into chunks of at most ``size`` characters."""
    chunks: list[tuple[int, int]] = []
    current_start: int | None = None
    current_end = 0
    for piece_start, piece_end in pieces:
        piece_len = piece_end - piece_start
        if piece_len > size:
            if current_start is not None:
                chunks.append((current_start, current_end))
                current_start = None
            chunks.extend(_hard_split(text, piece_start, piece_end, size, overlap))
            continue
        if current_start is None:
            current_start, current_end = piece_start, piece_end
            continue
        gap = max(piece_start - current_end, 0)
        if current_end - current_start + gap + piece_len <= size:
            current_end = piece_end
            continue
        chunks.append((current_start, current_end))
        if overlap > 0:
            tail_start = max(current_end - overlap, current_start)
            current_start = min(tail_start, piece_start)
        else:
            current_start = piece_start
        current_start = max(current_start, piece_end - size)
        current_end = piece_end
    if current_start is not None:
        chunks.append((current_start, current_end))
    return chunks


def _hard_split(
    text: str,
    start: int,
    end: int,
    size: int,
    overlap: int,
) -> list[tuple[int, int]]:
    """Split an oversized atomic piece on line boundaries as a fallback.

    Invariants (each loop step): ``start <= position < span_end <= end``, so every
    span is non-empty, stays inside ``[start, end)``, consecutive spans leave no
    gap, and ``position`` strictly increases, guaranteeing termination. Overlap is
    applied only when stepping back by ``overlap`` still lands after the current
    span start; otherwise the next span starts where this one ended. Without that
    guard, a line break near the window start (``span_end - overlap <= position``)
    moved ``position`` backwards and the loop never ended.
    """
    spans: list[tuple[int, int]] = []
    position = start
    while position < end:
        span_end = min(position + size, end)
        if span_end < end:
            newline = text.rfind("\n", position, span_end)
            if newline > position:
                span_end = newline + 1
        spans.append((position, span_end))
        if span_end >= end:
            break
        overlapped = span_end - overlap
        position = overlapped if overlap and overlapped > position else span_end
    return spans
