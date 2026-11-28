"""Human-friendly formatting of configuration validation errors."""

from __future__ import annotations

import difflib

from pydantic import ValidationError

from pilotrag.core.exceptions import ConfigurationError, UnknownProviderError

_PROVIDER_SECTIONS = ("embeddings", "llm", "vector_store")
_STRATEGY_SECTIONS = ("chunking", "retrieval", "reranking")


def format_validation_error(exc: Exception) -> str:
    """Render a validation failure as one line per field error with a fix hint."""
    if isinstance(exc, ValidationError):
        lines = ["Configuration is invalid:"]
        for error in exc.errors():
            location = ".".join(str(part) for part in error["loc"]) or "<root>"
            lines.append(f"  {location}: {error['msg']}")
        return "\n".join(lines)
    if isinstance(exc, ConfigurationError):
        return str(exc)
    return f"Configuration is invalid: {exc}"


def unknown_provider(kind: str, name: str, available: list[str]) -> UnknownProviderError:
    """Build an error for an unknown provider, suggesting close matches."""
    suggestion = _closest_match(name, available)
    hint = f"Available {kind} providers: {', '.join(available) or '(none registered)'}."
    if suggestion:
        hint += f" Did you mean '{suggestion}'?"
    return UnknownProviderError(
        f"Unknown {kind} provider '{name}'.",
        hint=hint,
    )


def unknown_strategy(kind: str, name: str, available: list[str]) -> UnknownProviderError:
    """Build an error for an unknown strategy, suggesting close matches."""
    suggestion = _closest_match(name, available)
    hint = f"Available {kind} strategies: {', '.join(available) or '(none registered)'}."
    if suggestion:
        hint += f" Did you mean '{suggestion}'?"
    return UnknownProviderError(
        f"Unknown {kind} strategy '{name}'.",
        hint=hint,
    )


def _closest_match(name: str, available: list[str]) -> str | None:
    """Return the closest available name for ``name``, if any."""
    matches = difflib.get_close_matches(name, available, n=1)
    return matches[0] if matches else None
