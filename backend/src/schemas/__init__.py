"""Pydantic API request and response schemas with camelCase serialization."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

from src.models import DeliveryAttempt, InventoryItem, Profile, SupplyRequest

T = TypeVar("T")


class ApiModel(BaseModel):
    """Base schema ignoring unexpected client fields (e.g., forged role/org fields)."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class ErrorResponse(ApiModel):
    error: str
    message: str


class HealthResponse(ApiModel):
    status: str = "ok"


class ProfileUpdateRequest(ApiModel):
    displayName: str | None = None
    region: str | None = None
    availability: str | None = None


class ProfileResponse(ApiModel):
    userId: str
    role: str
    membershipRole: str | None = None
    organisationId: str | None = None
    displayName: str
    region: str | None = None
    availability: str | None = None

    @classmethod
    def from_domain(cls, profile: Profile) -> "ProfileResponse":
        return cls(
            userId=profile.user_id,
            role=profile.role,
            membershipRole=profile.membership_role,
            organisationId=profile.organisation_id,
            displayName=profile.display_name,
            region=profile.region,
            availability=profile.availability,
        )


class CreateRequestBody(ApiModel):
    region: Any
    itemType: Any
    quantity: Any


class RequestResponse(ApiModel):
    requestId: str
    requesterId: str
    status: str
    dispatchStatus: str
    region: str
    itemType: str
    quantity: int
    matchStatus: str
    proposedInventoryId: str | None = None
    proposedOrganisationId: str | None = None
    allocatedInventoryId: str | None = None
    allocatedOrganisationId: str | None = None
    allocatedQuantity: int | None = None
    rejectedInventoryIds: list[str]
    attemptCount: int
    attemptedVolunteerIds: list[str]
    activeDeliveryId: str | None = None
    assignmentBlockReason: str | None = None
    createdAt: str
    updatedAt: str

    @classmethod
    def from_domain(cls, req: SupplyRequest) -> "RequestResponse":
        return cls(
            requestId=req.request_id,
            requesterId=req.requester_id,
            status=req.status,
            dispatchStatus=req.dispatch_status,
            region=req.region,
            itemType=req.item_type,
            quantity=req.quantity,
            matchStatus=req.match_status,
            proposedInventoryId=req.proposed_inventory_id,
            proposedOrganisationId=req.proposed_organisation_id,
            allocatedInventoryId=req.allocated_inventory_id,
            allocatedOrganisationId=req.allocated_organisation_id,
            allocatedQuantity=req.allocated_quantity,
            rejectedInventoryIds=list(req.rejected_inventory_ids),
            attemptCount=req.attempt_count,
            attemptedVolunteerIds=list(req.attempted_volunteer_ids),
            activeDeliveryId=req.active_delivery_id,
            assignmentBlockReason=req.assignment_block_reason,
            createdAt=req.created_at,
            updatedAt=req.updated_at,
        )


class CreateInventoryBody(ApiModel):
    region: Any
    itemType: Any
    availableQty: Any


class UpdateInventoryBody(ApiModel):
    availableQtyDelta: Any


class InventoryResponse(ApiModel):
    inventoryId: str
    organisationId: str
    region: str
    itemType: str
    availableQty: int
    reservedQty: int
    createdAt: str
    updatedAt: str

    @classmethod
    def from_domain(cls, item: InventoryItem) -> "InventoryResponse":
        return cls(
            inventoryId=item.inventory_id,
            organisationId=item.organisation_id,
            region=item.region,
            itemType=item.item_type,
            availableQty=item.available_qty,
            reservedQty=item.reserved_qty,
            createdAt=item.created_at,
            updatedAt=item.updated_at,
        )


class DeliveryResponse(ApiModel):
    deliveryId: str
    requestId: str
    inventoryId: str
    organisationId: str
    volunteerId: str
    attemptNumber: int
    status: str
    quantity: int
    region: str
    itemType: str
    expiresAt: str
    createdAt: str
    updatedAt: str

    @classmethod
    def from_domain(cls, delivery: DeliveryAttempt) -> "DeliveryResponse":
        return cls(
            deliveryId=delivery.delivery_id,
            requestId=delivery.request_id,
            inventoryId=delivery.inventory_id,
            organisationId=delivery.organisation_id,
            volunteerId=delivery.volunteer_id,
            attemptNumber=delivery.attempt_number,
            status=delivery.status,
            quantity=delivery.quantity,
            region=delivery.region,
            itemType=delivery.item_type,
            expiresAt=delivery.expires_at,
            createdAt=delivery.created_at,
            updatedAt=delivery.updated_at,
        )


class AllocationResponse(ApiModel):
    request: RequestResponse
    assignment: DeliveryResponse | None = None


class ManualAssignmentBody(ApiModel):
    volunteerId: Any


class DeclineResponse(ApiModel):
    delivery: DeliveryResponse
    requestId: str
    dispatchStatus: str
    attemptCount: int
    assignmentBlockReason: str | None = None
    nextAssignment: DeliveryResponse | None = None


class DeliverResponse(ApiModel):
    delivery: DeliveryResponse
    requestStatus: str
    dispatchStatus: str


class AttemptListResponse(ApiModel):
    items: list[DeliveryResponse]


class PaginatedResponse(ApiModel, Generic[T]):
    items: list[T]
    nextToken: str | None = None
