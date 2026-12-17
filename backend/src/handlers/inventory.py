"""Inventory endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from src.container import AppContainer, get_container, get_current_user
from src.models import Profile
from src.schemas import (
    CreateInventoryBody,
    InventoryResponse,
    PaginatedResponse,
    UpdateInventoryBody,
)

router = APIRouter(tags=["Inventory"])


@router.post("/inventory", response_model=InventoryResponse, status_code=status.HTTP_201_CREATED)
def create_inventory(
    body: CreateInventoryBody,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> InventoryResponse:
    """Create a new inventory row for the authenticated organisation."""
    item = container.inventory.create_inventory(
        caller,
        region=body.region,
        item_type=body.itemType,
        available_qty=body.availableQty,
    )
    return InventoryResponse.from_domain(item)


@router.get("/organisations/me/inventory", response_model=PaginatedResponse[InventoryResponse], status_code=200)
def list_my_organisation_inventory(
    limit: int | None = Query(default=None),
    nextToken: str | None = Query(default=None),
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> PaginatedResponse[InventoryResponse]:
    """List paginated inventory rows belonging to the caller's organisation."""
    items, next_token = container.inventory.list_organisation_inventory(
        caller,
        limit=limit,
        next_token=nextToken,
    )
    return PaginatedResponse[InventoryResponse](
        items=[InventoryResponse.from_domain(item) for item in items],
        nextToken=next_token,
    )


@router.get("/inventory/{inventoryId}", response_model=InventoryResponse, status_code=200)
def get_inventory(
    inventoryId: str,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> InventoryResponse:
    """Retrieve a single inventory row for members of its owning organisation."""
    item = container.inventory.get_inventory(caller, inventoryId)
    return InventoryResponse.from_domain(item)


@router.patch("/inventory/{inventoryId}", response_model=InventoryResponse, status_code=200)
def update_inventory(
    inventoryId: str,
    body: UpdateInventoryBody,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> InventoryResponse:
    """Adjust `availableQty` using `availableQtyDelta` without modifying `reservedQty`."""
    item = container.inventory.adjust_available_qty(
        caller,
        inventoryId,
        available_qty_delta=body.availableQtyDelta,
    )
    return InventoryResponse.from_domain(item)
