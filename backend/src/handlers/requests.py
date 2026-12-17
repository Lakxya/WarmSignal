"""Resource request and proposal endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, Response, status

from src.container import AppContainer, get_container, get_current_user
from src.models import Profile
from src.schemas import CreateRequestBody, PaginatedResponse, RequestResponse

router = APIRouter(tags=["Requests"])


@router.post("/requests", response_model=RequestResponse, status_code=status.HTTP_201_CREATED)
def create_request(
    body: CreateRequestBody,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> RequestResponse:
    """Create an OPEN request idempotently and run inventory matching."""
    req, created = container.requests.create_request(
        caller,
        idempotency_key=idempotency_key,
        region=body.region,
        item_type=body.itemType,
        quantity=body.quantity,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return RequestResponse.from_domain(req)


@router.get("/requests/mine", response_model=PaginatedResponse[RequestResponse], status_code=200)
def list_my_requests(
    limit: int | None = Query(default=None),
    nextToken: str | None = Query(default=None),
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> PaginatedResponse[RequestResponse]:
    """List the authenticated requester's requests, newest first."""
    items, next_token = container.requests.list_my_requests(
        caller,
        limit=limit,
        next_token=nextToken,
    )
    return PaginatedResponse[RequestResponse](
        items=[RequestResponse.from_domain(item) for item in items],
        nextToken=next_token,
    )


@router.get("/requests/{requestId}", response_model=RequestResponse, status_code=200)
def get_request(
    requestId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> RequestResponse:
    """Retrieve a single request if the caller is authorized to view it."""
    req = container.requests.get_request_for_caller(caller, requestId)
    return RequestResponse.from_domain(req)


@router.post("/requests/{requestId}/cancel", response_model=RequestResponse, status_code=200)
def cancel_request(
    requestId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> RequestResponse:
    """Cancel an OPEN request owned by the caller."""
    req = container.requests.cancel_request(caller, requestId)
    return RequestResponse.from_domain(req)


@router.post("/requests/{requestId}/match", response_model=RequestResponse, status_code=200)
def rematch_request(
    requestId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> RequestResponse:
    """Re-run matching for an OPEN, UNMATCHED request owned by the caller."""
    req = container.requests.rematch_request(caller, requestId)
    return RequestResponse.from_domain(req)


@router.post("/requests/{requestId}/proposal/reject", response_model=RequestResponse, status_code=200)
def reject_proposal(
    requestId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> RequestResponse:
    """Reject the current proposal as coordinator of `proposedOrganisationId` and rematch."""
    req = container.requests.reject_proposal(caller, requestId)
    return RequestResponse.from_domain(req)
