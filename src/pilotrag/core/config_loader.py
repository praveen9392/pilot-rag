"""YAML config loading, environment overrides and ``${ENV}`` resolution."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml

from pilotrag.core.config import PilotRAGSettings
from pilotrag.core.exceptions import ConfigurationError

_ENV_PREFIX = "PILOTRAG__"
_ENV_REF_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_MAX_CONFIG_BYTES = 512 * 1024


def load_config(
    path: str | Path,
    *,
    overrides: dict[str, Any] | None = None,
) -> PilotRAGSettings:
    """Load, validate and return settings from a YAML file.

    Raises:
        ConfigurationError: If the file is missing, unreadable, not a mapping,
            contains unresolved ``${ENV}`` references or fails validation.
    """
    config_path = Path(path)
    if not config_path.is_file():
        raise ConfigurationError(
            f"Config file not found: {config_path}",
            hint=(
                "Copy an example config (e.g. examples/markdown_qa/pilotrag.yaml) or point "
                "--config at a YAML file; see docs/development/configuration.md."
            ),
        )
    try:
        raw_text = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigurationError(f"Cannot read config file: {config_path}") from exc
    if len(raw_text.encode("utf-8")) > _MAX_CONFIG_BYTES:
        raise ConfigurationError(
            f"Config file exceeds {_MAX_CONFIG_BYTES} bytes: {config_path}",
        )
    try:
        raw = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise ConfigurationError(f"Invalid YAML in {config_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigurationError(
            f"Config root must be a mapping, got {type(raw).__name__}",
            hint="Start the file with 'version: 1' and nest settings under keys.",
        )
    return config_from_mapping(raw, overrides=overrides)


def config_from_mapping(
    raw: dict[str, Any],
    *,
    overrides: dict[str, Any] | None = None,
) -> PilotRAGSettings:
    """Validate a raw mapping into settings after env overrides and ${ENV} resolution.

    Raises:
        ConfigurationError: If validation fails; the message lists every field error.
    """
    merged = _deep_merge(raw, overrides or {})
    merged = _deep_merge(merged, _env_overrides())
    merged = _resolve_env_refs(merged)
    try:
        return PilotRAGSettings.model_validate(merged)
    except Exception as exc:
        from pilotrag.core.config_errors import format_validation_error

        raise ConfigurationError(format_validation_error(exc)) from exc


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Return a deep merge of ``overlay`` into ``base`` without mutating either."""
    result = dict(base)
    for key, value in overlay.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _env_overrides() -> dict[str, Any]:
    """Build a nested override mapping from PILOTRAG__SECTION__KEY variables."""
    overrides: dict[str, Any] = {}
    for name, text in os.environ.items():
        if not name.startswith(_ENV_PREFIX):
            continue
        parts = name[len(_ENV_PREFIX) :].lower().split("__")
        if not all(parts):
            continue
        node = overrides
        for part in parts[:-1]:
            child = node.setdefault(part, {})
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        node[parts[-1]] = _parse_scalar(text)
    return overrides


def _parse_scalar(text: str) -> Any:
    """Parse an environment value as YAML so lists, numbers and bools work."""
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError:
        return text
    return text if value is None else value


def _resolve_env_refs(node: Any) -> Any:
    """Replace ``${NAME}`` references in string values from the environment.

    Raises:
        ConfigurationError: If a referenced environment variable is not set.
    """
    if isinstance(node, dict):
        return {key: _resolve_env_refs(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_resolve_env_refs(item) for item in node]
    if isinstance(node, str):

        def _substitute(match: re.Match[str]) -> str:
            name = match.group(1)
            value = os.environ.get(name)
            if value is None:
                raise ConfigurationError(
                    f"Environment variable '{name}' referenced in config is not set.",
                    hint=f"Set {name} or remove the ${{{name}}} reference.",
                )
            return value

        return _ENV_REF_PATTERN.sub(_substitute, node)
    return node
