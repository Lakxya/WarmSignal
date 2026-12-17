"""Organisation dispatch, attempt audit trail, and volunteer assignment endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from src.container import AppContainer, get_container, get_current_user
from src.models import Profile
from src.schemas import (
    AttemptListResponse,
    DeliveryResponse,
    ManualAssignmentBody,
    PaginatedResponse,
    RequestResponse,
)

router = APIRouter(tags=["Assignments"])


@router.get("/organisations/me/dispatch", response_model=PaginatedResponse[RequestResponse], status_code=200)
def list_organisation_dispatch(
    dispatchStatus: str | None = Query(default=None),
    limit: int | None = Query(default=None),
    nextToken: str | None = Query(default=None),
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> PaginatedResponse[RequestResponse]:
    """List paginated allocated requests for the caller's organisation."""
    items, next_token = container.requests.list_organisation_dispatch(
        caller,
        dispatch_status=dispatchStatus,
        limit=limit,
        next_token=nextToken,
    )
    return PaginatedResponse[RequestResponse](
        items=[RequestResponse.from_domain(item) for item in items],
        nextToken=next_token,
    )


@router.get("/requests/{requestId}/attempts", response_model=AttemptListResponse, status_code=200)
def list_request_attempts(
    requestId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> AttemptListResponse:
    """Return ordered assignment attempt audit records for an authorized caller."""
    attempts = container.assignment.list_attempts_for_request(caller, requestId)
    return AttemptListResponse(items=[DeliveryResponse.from_domain(item) for item in attempts])


@router.get("/volunteers/me/assignments", response_model=PaginatedResponse[DeliveryResponse], status_code=200)
def list_my_assignments(
    limit: int | None = Query(default=None),
    nextToken: str | None = Query(default=None),
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> PaginatedResponse[DeliveryResponse]:
    """List paginated delivery attempts assigned to the authenticated volunteer."""
    items, next_token = container.assignment.list_my_assignments(
        caller,
        limit=limit,
        next_token=nextToken,
    )
    return PaginatedResponse[DeliveryResponse](
        items=[DeliveryResponse.from_domain(item) for item in items],
        nextToken=next_token,
    )


@router.post("/requests/{requestId}/assignments", response_model=DeliveryResponse, status_code=200)
def manual_assign_volunteer(
    requestId: str,
    body: ManualAssignmentBody,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> DeliveryResponse:
    """Allow an organisation coordinator to assign an eligible volunteer when blocked on NO_ELIGIBLE_VOLUNTEER."""
    delivery = container.assignment.manual_assign(
        caller,
        requestId,
        volunteer_id=body.volunteerId,
    )
    return DeliveryResponse.from_domain(delivery)
