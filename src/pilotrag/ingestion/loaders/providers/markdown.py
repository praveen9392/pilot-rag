"""Native Markdown loader with frontmatter, title and heading metadata."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from pilotrag.core.exceptions import DocumentReadError
from pilotrag.core.ids import document_id, sha256_hex
from pilotrag.core.types import SourceDocument, SourceRef

logger = logging.getLogger(__name__)

_FRONTMATTER_DELIMITER = "---"
_MAX_FRONTMATTER_BYTES = 64 * 1024
_MEDIA_TYPE = "text/markdown"


class MarkdownLoaderSettings(BaseModel):
    """Settings for the built-in Markdown loader (currently optionless)."""

    model_config = ConfigDict(extra="forbid")


class MarkdownLoader:
    """Reads UTF-8 Markdown files, extracting frontmatter and title metadata."""

    name = "markdown"
    extensions = frozenset({".md", ".markdown"})
    media_types = frozenset({_MEDIA_TYPE})

    def read(self, ref: SourceRef) -> SourceDocument:
        """Read and normalize one Markdown file.

        Raises:
            DocumentReadError: If the file cannot be read, is not valid UTF-8,
                or has malformed frontmatter.
        """
        path = Path(ref.path)
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise DocumentReadError(
                f"Cannot read '{ref.relative_path}': {exc}",
                hint="Check file permissions; use documents.on_error: skip to ignore it.",
            ) from exc
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentReadError(
                f"'{ref.relative_path}' is not valid UTF-8: {exc}",
                hint="Re-encode the file as UTF-8 or use documents.on_error: skip.",
            ) from exc
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        frontmatter, body = _split_frontmatter(text, ref.relative_path)
        title = _extract_title(frontmatter, body)
        metadata: dict[str, object] = {
            "title": title,
            "modified_at": path.stat().st_mtime,
        }
        metadata.update(frontmatter if isinstance(frontmatter, dict) else {})
        return SourceDocument(
            id=document_id(ref.relative_path),
            uri=path.resolve().as_uri(),
            relative_path=ref.relative_path,
            text=body,
            media_type=_MEDIA_TYPE,
            content_hash=sha256_hex(raw),
            metadata=_json_safe(metadata),
        )


def _split_frontmatter(text: str, relative_path: str) -> tuple[object, str]:
    """Split YAML frontmatter from the body, enforcing a size cap.

    Raises:
        DocumentReadError: If frontmatter is unterminated or not a mapping.
    """
    if not text.startswith(_FRONTMATTER_DELIMITER + "\n"):
        return {}, text
    closing = text.find("\n" + _FRONTMATTER_DELIMITER, len(_FRONTMATTER_DELIMITER))
    if closing == -1:
        raise DocumentReadError(
            f"'{relative_path}' has unterminated frontmatter.",
            hint="Close the frontmatter block with a '---' line.",
        )
    block = text[len(_FRONTMATTER_DELIMITER) + 1 : closing]
    if len(block.encode("utf-8")) > _MAX_FRONTMATTER_BYTES:
        raise DocumentReadError(
            f"'{relative_path}' frontmatter exceeds {_MAX_FRONTMATTER_BYTES} bytes.",
        )
    body = text[closing + len(_FRONTMATTER_DELIMITER) + 1 :]
    try:
        data = yaml.safe_load(block)
    except yaml.YAMLError as exc:
        raise DocumentReadError(
            f"'{relative_path}' has invalid frontmatter YAML: {exc}",
        ) from exc
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise DocumentReadError(
            f"'{relative_path}' frontmatter must be a mapping.",
        )
    return data, body


def _extract_title(frontmatter: object, body: str) -> str | None:
    """Return the frontmatter title or the first ATX H1 heading text."""
    if isinstance(frontmatter, dict):
        title = frontmatter.get("title")
        if isinstance(title, str):
            return title
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None


def _json_safe(metadata: dict[str, object]) -> dict[str, object]:
    """Coerce metadata values into JSON-compatible primitives."""
    safe: dict[str, object] = {}
    for key, value in metadata.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            safe[key] = value
        else:
            safe[key] = str(value)
    return safe
