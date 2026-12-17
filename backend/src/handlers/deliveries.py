"""Delivery lifecycle endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.container import AppContainer, get_container, get_current_user
from src.models import Profile
from src.schemas import DeclineResponse, DeliverResponse, DeliveryResponse

router = APIRouter(tags=["Deliveries"])


@router.get("/deliveries/{deliveryId}", response_model=DeliveryResponse, status_code=200)
def get_delivery(
    deliveryId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> DeliveryResponse:
    """Retrieve delivery details for the assigned volunteer, organisation member, or requester."""
    delivery = container.assignment.get_delivery_for_caller(caller, deliveryId)
    return DeliveryResponse.from_domain(delivery)


@router.post("/deliveries/{deliveryId}/accept", response_model=DeliveryResponse, status_code=200)
def accept_delivery(
    deliveryId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> DeliveryResponse:
    """Accept a pending delivery offer before its 15-minute deadline."""
    delivery = container.assignment.accept_delivery(caller, deliveryId)
    return DeliveryResponse.from_domain(delivery)


@router.post("/deliveries/{deliveryId}/decline", response_model=DeclineResponse, status_code=200)
def decline_delivery(
    deliveryId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> DeclineResponse:
    """Decline a pending delivery offer and trigger reassignment if attempts remain."""
    delivery, req, next_delivery = container.assignment.decline_delivery(caller, deliveryId)
    return DeclineResponse(
        delivery=DeliveryResponse.from_domain(delivery),
        requestId=req.request_id,
        dispatchStatus=req.dispatch_status,
        attemptCount=req.attempt_count,
        assignmentBlockReason=req.assignment_block_reason,
        nextAssignment=DeliveryResponse.from_domain(next_delivery) if next_delivery is not None else None,
    )


@router.post("/deliveries/{deliveryId}/start", response_model=DeliveryResponse, status_code=200)
def start_delivery(
    deliveryId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> DeliveryResponse:
    """Transition an ACCEPTED delivery to IN_TRANSIT."""
    delivery = container.assignment.start_delivery(caller, deliveryId)
    return DeliveryResponse.from_domain(delivery)


@router.post("/deliveries/{deliveryId}/deliver", response_model=DeliverResponse, status_code=200)
def complete_delivery(
    deliveryId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> DeliverResponse:
    """Complete a delivery from ACCEPTED or IN_TRANSIT, releasing reserved stock once."""
    delivery, req = container.assignment.complete_delivery(caller, deliveryId)
    return DeliverResponse(
        delivery=DeliveryResponse.from_domain(delivery),
        requestStatus=req.status,
        dispatchStatus=req.dispatch_status,
    )
