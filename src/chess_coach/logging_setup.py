"""Logging setup with RotatingFileHandler and regex secret redaction."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from chess_coach import config

_BEARER_RE = re.compile(r"(Authorization\s*:\s*Bearer\s+)(\S+)", re.IGNORECASE)
_KV_SECRET_RE = re.compile(
    r"((?:api[_-]?key|token|secret|password|cookie|session)\s*[:=]\s*)(\S+)",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")


def redact_sensitive_text(text: str) -> str:
    """Redact bearer tokens, secret key-value pairs, and email addresses."""
    sanitized = _BEARER_RE.sub(r"\1[REDACTED]", text)
    sanitized = _KV_SECRET_RE.sub(r"\1[REDACTED]", sanitized)
    sanitized = _EMAIL_RE.sub("[REDACTED]", sanitized)
    return sanitized


class RedactingFilter(logging.Filter):
    """Logging filter that strips sensitive values before emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        rendered = record.getMessage()
        sanitized = redact_sensitive_text(rendered)
        record.msg = sanitized
        record.args = ()
        return True


def configure_logging(
    log_path: Path = config.LOG_FILE_PATH,
    level: int = logging.INFO,
) -> logging.Logger:
    """Idempotently configure the chess_coach root logger."""
    logger = logging.getLogger("chess_coach")
    logger.setLevel(level)
    logger.propagate = False

    resolved_path = log_path.resolve()
    for existing in logger.handlers:
        if isinstance(existing, RotatingFileHandler):
            if Path(existing.baseFilename).resolve() == resolved_path:
                return logger

    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redactor = RedactingFilter()

    file_handler = RotatingFileHandler(
        filename=str(resolved_path),
        maxBytes=config.LOG_MAX_BYTES,
        backupCount=config.LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(redactor)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger
