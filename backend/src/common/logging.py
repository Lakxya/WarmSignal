"""Structured logging utilities that redact sensitive authentication fields."""

from __future__ import annotations

import json
import logging
from typing import Any

from src.common.time import utc_now_str

_REDACTED_KEYS = {
    "authorization",
    "token",
    "id_token",
    "access_token",
    "refresh_token",
    "password",
    "secret",
    "email",
}


def get_logger(name: str = "warmsignal") -> logging.Logger:
    """Return a configured logger without duplicate stream handlers."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def _sanitize_value(key: str, value: Any) -> Any:
    if key.lower() in _REDACTED_KEYS:
        return "[REDACTED]"
    if isinstance(value, dict):
        return {k: _sanitize_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(key, item) for item in value]
    return value


def log_event(operation: str, *, level: int = logging.INFO, **fields: Any) -> None:
    """Emit a structured JSON log record with sensitive fields redacted."""
    logger = get_logger()
    payload = {
        "timestamp": utc_now_str(),
        "operation": operation,
        **{k: _sanitize_value(k, v) for k, v in fields.items()},
    }
    logger.log(level, json.dumps(payload, default=str))
