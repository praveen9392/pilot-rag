"""Shared on-disk index layout contract between the lifecycle and store factories."""

from __future__ import annotations

CURRENT_FILE = "CURRENT"
GENERATIONS_DIR = "generations"
STAGING_PREFIX = ".staging-"
META_FILE = "index_meta.json"
LOCK_FILE = ".ingest.lock"
