"""Organisation proposals, atomic allocation, and release endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query

from src.container import AppContainer, get_container, get_current_user
from src.models import Profile
from src.schemas import (
    AllocationResponse,
    DeliveryResponse,
    PaginatedResponse,
    RequestResponse,
)

router = APIRouter(tags=["Allocations"])


@router.get("/organisations/me/proposals", response_model=PaginatedResponse[RequestResponse], status_code=200)
def list_my_proposals(
    limit: int | None = Query(default=None),
    nextToken: str | None = Query(default=None),
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> PaginatedResponse[RequestResponse]:
    """List paginated open proposals targeted at the caller's organisation."""
    items, next_token = container.requests.list_organisation_proposals(
        caller,
        limit=limit,
        next_token=nextToken,
    )
    return PaginatedResponse[RequestResponse](
        items=[RequestResponse.from_domain(item) for item in items],
        nextToken=next_token,
    )


@router.post("/requests/{requestId}/allocation", response_model=AllocationResponse, status_code=200)
def approve_allocation(
    requestId: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> AllocationResponse:
    """Atomically reserve inventory for a proposal and trigger volunteer assignment."""
    req, delivery = container.allocation.approve_allocation(
        caller,
        requestId,
        idempotency_key=idempotency_key,
    )
    return AllocationResponse(
        request=RequestResponse.from_domain(req),
        assignment=DeliveryResponse.from_domain(delivery) if delivery is not None else None,
    )


@router.post("/requests/{requestId}/allocation/release", response_model=RequestResponse, status_code=200)
def release_allocation(
    requestId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> RequestResponse:
    """Release reserved stock and cancel an ALLOCATED request before acceptance."""
    req = container.allocation.release_allocation(caller, requestId)
    return RequestResponse.from_domain(req)
