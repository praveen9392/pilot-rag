"""Logging setup helpers for the CLI and library users."""

from __future__ import annotations

import json
import logging
import sys

from pilotrag.core.config import LoggingSettings
from pilotrag.core.secrets import RedactingFilter, global_secret_registry

LOGGER_NAMESPACE = "pilotrag"


def configure_logging(settings: LoggingSettings) -> None:
    """Configure the pilotrag logger for CLI usage.

    Library users should configure logging themselves; this attaches a handler
    to the ``pilotrag`` namespace only.
    """
    logger = logging.getLogger(LOGGER_NAMESPACE)
    logger.setLevel(settings.level.upper())
    handler = logging.StreamHandler(sys.stderr)
    if settings.format == "json":
        handler.setFormatter(_JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"),
        )
    if settings.redact:
        handler.addFilter(RedactingFilter(global_secret_registry()))
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.propagate = False


class _JsonFormatter(logging.Formatter):
    """Formats records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        """Render one record as JSON with safe extras."""
        payload: dict[str, object] = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key in _RESERVED_ATTRS or key.startswith("_"):
                continue
            if isinstance(value, (str, int, float, bool)) or value is None:
                payload[key] = value
        return json.dumps(payload)

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        """Return the record time formatted for JSON output."""
        return super().formatTime(record, datefmt)


_RESERVED_ATTRS = frozenset(
    logging.LogRecord(
        name="x",
        level=0,
        pathname="p",
        lineno=0,
        msg="m",
        args=(),
        exc_info=None,
    ).__dict__,
)
