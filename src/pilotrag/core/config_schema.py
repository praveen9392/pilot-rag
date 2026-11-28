"""JSON schema export for the configuration model (docs and Phase 2 templates)."""

from __future__ import annotations

from typing import Any

from pilotrag.core.config import PilotRAGSettings


def export_config_schema() -> dict[str, Any]:
    """Return the JSON schema describing the versioned configuration format."""
    return PilotRAGSettings.model_json_schema()
