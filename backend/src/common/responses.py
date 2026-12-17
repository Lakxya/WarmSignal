"""Pagination and response formatting helpers."""

from __future__ import annotations

import base64
import json
from typing import Any, Sequence, TypeVar

from src.common.errors import ValidationError

T = TypeVar("T")


def encode_next_token(offset: int) -> str:
    """Encode an integer pagination offset into an opaque string token."""
    raw = json.dumps({"offset": offset}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_next_token(token: str | None) -> int:
    """Decode an opaque pagination token into a non-negative integer offset."""
    if token is None or token == "":
        return 0
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
        offset = payload["offset"]
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("Invalid offset")
        return offset
    except Exception as exc:
        raise ValidationError("Invalid nextToken.") from exc


def paginate_items(items: Sequence[T], limit: int, next_token: str | None) -> tuple[list[T], str | None]:
    """Slice a sorted sequence into `(page_items, next_token)`."""
    offset = decode_next_token(next_token)
    if offset >= len(items):
        return [], None
    end = offset + limit
    page = list(items[offset:end])
    out_token = encode_next_token(end) if end < len(items) else None
    return page, out_token


def error_response_body(error_code: str, message: str) -> dict[str, Any]:
    """Return the documented `{error, message}` JSON error body."""
    return {"error": error_code, "message": message}
