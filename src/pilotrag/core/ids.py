"""Deterministic identifier and hashing helpers."""

from __future__ import annotations

import hashlib

ID_LENGTH = 32


def sha256_hex(data: bytes) -> str:
    """Return the full sha256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def document_id(relative_path: str) -> str:
    """Return a stable document identifier derived from its relative path."""
    return hashlib.sha256(relative_path.encode("utf-8")).hexdigest()[:ID_LENGTH]


def chunk_id(
    document_id: str,
    ordinal: int,
    chunker_fingerprint: str,
    text: str,
) -> str:
    """Return a deterministic chunk identifier from its identity inputs."""
    payload = "\x00".join(
        (document_id, str(ordinal), chunker_fingerprint, text),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:ID_LENGTH]


def fingerprint_digest(parts: dict[str, str]) -> str:
    """Return a short digest over sorted fingerprint key/value pairs."""
    canonical = "\x00".join(f"{key}={parts[key]}" for key in sorted(parts))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:ID_LENGTH]
