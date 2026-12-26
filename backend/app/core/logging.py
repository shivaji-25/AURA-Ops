from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from .redaction import redact_text

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


class JsonUtcFormatter(logging.Formatter):
    """Structured UTC JSON log formatter aligned with AURA-Ops Phase 4 requirements."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", request_id_ctx.get()),
            "message": redact_text(record.getMessage(), max_length=2000),
        }
        for attr in ("operation", "status_code", "duration_ms", "method", "path"):
            if hasattr(record, attr):
                payload[attr] = getattr(record, attr)
        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info), max_length=2000)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler()
    handler.setFormatter(JsonUtcFormatter())
    root.handlers = [handler]
