"""Domain models representing WarmSignal entities."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Profile:
    """User profile stored in the Profiles repository."""

    user_id: str
    role: str
    display_name: str
    region: str | None = None
    membership_role: str | None = None
    organisation_id: str | None = None
    availability: str | None = None
    current_assignment_id: str | None = None
    created_at: str = ""
    updated_at: str = ""
    version: int = 1


@dataclass
class SupplyRequest:
    """Resource request and allocation state stored in the Requests repository."""

    request_id: str
    requester_id: str
    region: str
    item_type: str
    quantity: int
    status: str
    dispatch_status: str
    allocated_inventory_id: str | None = None
    allocated_organisation_id: str | None = None
    allocated_quantity: int | None = None
    proposed_inventory_id: str | None = None
    proposed_organisation_id: str | None = None
    match_status: str = "UNMATCHED"
    rejected_inventory_ids: list[str] = field(default_factory=list)
    attempt_count: int = 0
    attempted_volunteer_ids: list[str] = field(default_factory=list)
    active_delivery_id: str | None = None
    assignment_block_reason: str | None = None
    allocation_idempotency_key: str | None = None
    last_notified_event_key: str | None = None
    created_at: str = ""
    updated_at: str = ""


@dataclass
class InventoryItem:
    """Organisation supply inventory stored in the Inventory repository."""

    inventory_id: str
    organisation_id: str
    region: str
    item_type: str
    available_qty: int
    reserved_qty: int = 0
    created_at: str = ""
    updated_at: str = ""


@dataclass
class DeliveryAttempt:
    """Single volunteer assignment attempt stored in the Deliveries repository."""

    delivery_id: str
    request_id: str
    inventory_id: str
    organisation_id: str
    volunteer_id: str
    attempt_number: int
    status: str
    quantity: int
    region: str
    item_type: str
    expires_at: str
    created_at: str = ""
    updated_at: str = ""


@dataclass
class NotificationEvent:
    """Recorded local notification event."""

    event_key: str
    event_type: str
    request_id: str
    status: str
    message: str
    created_at: str
