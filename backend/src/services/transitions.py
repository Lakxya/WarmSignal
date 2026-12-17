"""Authoritative state transition tables and validation helpers."""

from __future__ import annotations

from src.common.errors import IllegalTransitionError

ALLOWED_REQUEST_TRANSITIONS: dict[str, frozenset[str]] = {
    "OPEN": frozenset({"CANCELLED", "ALLOCATED"}),
    "ALLOCATED": frozenset({"FULFILLED", "CANCELLED"}),
    "FULFILLED": frozenset(),
    "CANCELLED": frozenset(),
}

ALLOWED_DISPATCH_TRANSITIONS: dict[str, frozenset[str]] = {
    "READY": frozenset({"ASSIGNING", "CANCELLED"}),
    "ASSIGNING": frozenset({"NEEDS_COORDINATOR", "COMPLETED", "CANCELLED"}),
    "NEEDS_COORDINATOR": frozenset({"ASSIGNING", "CANCELLED"}),
    "COMPLETED": frozenset(),
    "CANCELLED": frozenset(),
}

ALLOWED_DELIVERY_TRANSITIONS: dict[str, frozenset[str]] = {
    "PENDING_ACCEPTANCE": frozenset({"ACCEPTED", "DECLINED", "EXPIRED", "CANCELLED"}),
    "ACCEPTED": frozenset({"IN_TRANSIT", "DELIVERED"}),
    "IN_TRANSIT": frozenset({"DELIVERED"}),
    "DELIVERED": frozenset(),
    "EXPIRED": frozenset(),
    "DECLINED": frozenset(),
    "CANCELLED": frozenset(),
}

ALLOWED_VOLUNTEER_AVAILABILITY_TRANSITIONS: dict[str, frozenset[str]] = {
    "AVAILABLE": frozenset({"OFFERED", "UNAVAILABLE"}),
    "OFFERED": frozenset({"ASSIGNED", "AVAILABLE"}),
    "ASSIGNED": frozenset({"AVAILABLE"}),
    "UNAVAILABLE": frozenset({"AVAILABLE"}),
}


def validate_request_transition(current: str, target: str) -> None:
    """Ensure request status transition `current -> target` is permitted."""
    if target not in ALLOWED_REQUEST_TRANSITIONS.get(current, frozenset()):
        raise IllegalTransitionError(f"Illegal request transition from {current} to {target}.")


def validate_dispatch_transition(current: str, target: str) -> None:
    """Ensure dispatch status transition `current -> target` is permitted."""
    if target not in ALLOWED_DISPATCH_TRANSITIONS.get(current, frozenset()):
        raise IllegalTransitionError(f"Illegal dispatch transition from {current} to {target}.")


def validate_delivery_transition(current: str, target: str) -> None:
    """Ensure delivery status transition `current -> target` is permitted."""
    if target not in ALLOWED_DELIVERY_TRANSITIONS.get(current, frozenset()):
        raise IllegalTransitionError(f"Illegal delivery transition from {current} to {target}.")


def validate_volunteer_availability_transition(current: str | None, target: str) -> None:
    """Ensure volunteer availability transition `current -> target` is permitted."""
    if current is None or target not in ALLOWED_VOLUNTEER_AVAILABILITY_TRANSITIONS.get(current, frozenset()):
        raise IllegalTransitionError(f"Illegal volunteer availability transition from {current} to {target}.")
