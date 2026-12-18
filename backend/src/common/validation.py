"""Domain constants and input validation helpers matching docs/api.md."""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from src.common.errors import ValidationError

ROLES = frozenset({"REQUESTER", "ORGANISATION", "VOLUNTEER"})

COGNITO_GROUP_TO_ROLE: dict[str, str] = {
    "Requester": "REQUESTER",
    "Organisation": "ORGANISATION",
    "Volunteer": "VOLUNTEER",
}

ITEM_TYPES = frozenset({"BLANKETS", "WARM_CLOTHING", "FOOD_PACKS"})

REQUEST_STATUSES = frozenset({"OPEN", "ALLOCATED", "FULFILLED", "CANCELLED"})
DISPATCH_STATUSES = frozenset({"READY", "ASSIGNING", "NEEDS_COORDINATOR", "COMPLETED", "CANCELLED"})
MATCH_STATUSES = frozenset({"PENDING", "UNMATCHED", "APPROVED"})
DELIVERY_STATUSES = frozenset(
    {
        "PENDING_ACCEPTANCE",
        "ACCEPTED",
        "IN_TRANSIT",
        "DELIVERED",
        "EXPIRED",
        "DECLINED",
        "CANCELLED",
    }
)
VOLUNTEER_AVAILABILITIES = frozenset({"AVAILABLE", "OFFERED", "ASSIGNED", "UNAVAILABLE"})
BLOCK_REASONS = frozenset({"NO_ELIGIBLE_VOLUNTEER", "ATTEMPT_LIMIT"})

MAX_ASSIGNMENT_ATTEMPTS = 3
MAX_REJECTED_INVENTORY_IDS = 10

MIN_QUANTITY = 1
MAX_QUANTITY = 100
MIN_QTY_DELTA = -1000
MAX_QTY_DELTA = 1000
MAX_DISPLAY_NAME_LEN = 80
MAX_VOLUNTEER_ID_LEN = 128
DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 50

REGION_PATTERN = re.compile(r"^[A-Z][A-Z0-9]{1,31}$")


def _require_strict_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} must be an integer.")
    return value


def validate_uuid(value: Any, field_name: str = "id") -> str:
    """Validate that `value` is a valid UUID string and return canonical lowercase form."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a valid UUID.")
    try:
        parsed = UUID(value.strip())
    except (ValueError, AttributeError) as exc:
        raise ValidationError(f"{field_name} must be a valid UUID.") from exc
    return str(parsed)


def validate_region(value: Any) -> str:
    """Validate `region` against `^[A-Z][A-Z0-9]{1,31}$`."""
    if not isinstance(value, str) or not REGION_PATTERN.fullmatch(value):
        raise ValidationError("region must match ^[A-Z][A-Z0-9]{1,31}$ (e.g. BHOPAL).")
    return value


def validate_item_type(value: Any) -> str:
    """Validate `itemType` against the allowed MVP catalog."""
    if not isinstance(value, str) or value not in ITEM_TYPES:
        raise ValidationError("itemType must be one of BLANKETS, WARM_CLOTHING, or FOOD_PACKS.")
    return value


def validate_quantity(value: Any) -> int:
    """Validate request `quantity` as an integer in [1, 100]."""
    qty = _require_strict_int(value, "quantity")
    if qty < MIN_QUANTITY or qty > MAX_QUANTITY:
        raise ValidationError(f"quantity must be between {MIN_QUANTITY} and {MAX_QUANTITY}.")
    return qty


def validate_initial_available_qty(value: Any) -> int:
    """Validate initial inventory `availableQty` as a non-negative integer."""
    qty = _require_strict_int(value, "availableQty")
    if qty < 0:
        raise ValidationError("availableQty must be greater than or equal to 0.")
    return qty


def validate_available_qty_delta(delta: Any, current_available_qty: int | None = None) -> int:
    """Validate `availableQtyDelta` is non-zero in [-1000, 1000] and keeps stock >= 0."""
    num = _require_strict_int(delta, "availableQtyDelta")
    if num == 0 or num < MIN_QTY_DELTA or num > MAX_QTY_DELTA:
        raise ValidationError(
            f"availableQtyDelta must be a non-zero integer between {MIN_QTY_DELTA} and {MAX_QTY_DELTA}."
        )
    if current_available_qty is not None and current_available_qty + num < 0:
        raise ValidationError("availableQtyDelta cannot reduce availableQty below 0.")
    return num


def validate_display_name(value: Any) -> str:
    """Validate `displayName` is a non-empty string up to 80 characters."""
    if not isinstance(value, str):
        raise ValidationError("displayName must be a string.")
    trimmed = value.strip()
    if not trimmed or len(trimmed) > MAX_DISPLAY_NAME_LEN:
        raise ValidationError(f"displayName must be between 1 and {MAX_DISPLAY_NAME_LEN} characters.")
    return trimmed


def validate_volunteer_id(value: Any) -> str:
    """Validate `volunteerId` length (1 to 128 characters)."""
    if not isinstance(value, str):
        raise ValidationError("volunteerId must be a string.")
    trimmed = value.strip()
    if not trimmed or len(trimmed) > MAX_VOLUNTEER_ID_LEN:
        raise ValidationError(f"volunteerId must be between 1 and {MAX_VOLUNTEER_ID_LEN} characters.")
    return trimmed


def validate_limit(value: int | None) -> int:
    """Validate pagination `limit` (default 20, range 1..50)."""
    if value is None:
        return DEFAULT_PAGE_LIMIT
    limit = _require_strict_int(value, "limit")
    if limit < 1 or limit > MAX_PAGE_LIMIT:
        raise ValidationError(f"limit must be between 1 and {MAX_PAGE_LIMIT}.")
    return limit


def validate_dispatch_status_filter(value: str | None) -> str | None:
    """Validate optional `dispatchStatus` query filter for organisation dispatch."""
    if value is None:
        return None
    allowed = {"ASSIGNING", "NEEDS_COORDINATOR", "COMPLETED", "CANCELLED"}
    if value not in allowed:
        raise ValidationError("dispatchStatus must be ASSIGNING, NEEDS_COORDINATOR, COMPLETED, or CANCELLED.")
    return value
