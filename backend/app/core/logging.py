"""Structured JSON logging configuration with correlation IDs and secret redaction."""

from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

trace_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("legacyx_trace_id", default=None)

_DSN_PASSWORD_RE = re.compile(r"([a-zA-Z0-9+._-]+://[^:\s/@]+:)([^@\s/]+)(@)")
_BEARER_RE = re.compile(r"(Bearer\s+)([A-Za-z0-9._~+/=-]{8,})", re.IGNORECASE)
_KV_SECRET_RE = re.compile(
    r"((?:api[_-]?key|password|passwd|secret|token|authorization)\s*[=:]\s*['\"]?)([^\s,'\";\)]+)",
    re.IGNORECASE,
)
_KEY_PREFIX_RE = re.compile(r"\b(sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{8,})\b")


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Mask URL passwords, bearer tokens, API key prefixes, and registered runtime secrets."""
    if not text:
        return text
    masked = _DSN_PASSWORD_RE.sub(r"\1***\3", text)
    masked = _BEARER_RE.sub(r"\1***", masked)
    masked = _KV_SECRET_RE.sub(r"\1***", masked)
    masked = _KEY_PREFIX_RE.sub("***", masked)
    for sec in extra_secrets:
        if sec and len(sec) >= 4 and sec in masked:
            masked = masked.replace(sec, "***")
    return masked


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON payloads with trace_id and secret masking."""

    def __init__(self, extra_secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self._extra_secrets = extra_secrets

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage(), self._extra_secrets),
        }
        trace_id = getattr(record, "trace_id", None) or trace_id_var.get()
        if trace_id:
            payload["trace_id"] = trace_id
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info), self._extra_secrets)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", *, secrets: tuple[str, ...] = ()) -> None:
    """Configure root and uvicorn loggers for structured, redacted JSON output."""
    root = logging.getLogger()
    root.setLevel(level.upper())

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(extra_secrets=secrets))

    root.handlers.clear()
    root.addHandler(handler)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(logger_name)
        uv_logger.handlers.clear()
        uv_logger.addHandler(handler)
        uv_logger.propagate = False
