"""Inventory management service for organisation stock."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from src.common.auth import require_role
from src.common.errors import ForbiddenError, NotFoundError
from src.common.logging import log_event
from src.common.responses import paginate_items
from src.common.time import utc_now_str
from src.common.validation import (
    validate_available_qty_delta,
    validate_initial_available_qty,
    validate_item_type,
    validate_limit,
    validate_region,
)
from src.models import InventoryItem, Profile
from src.repositories.inventory_repo import InventoryRepository
from src.repositories.transactions import TransactionManager


class InventoryService:
    """Manages organisation inventory rows while enforcing ownership and non-negative stock."""

    def __init__(self, inventory_repo: InventoryRepository, tx: TransactionManager) -> None:
        self._inventory_repo = inventory_repo
        self._tx = tx

    def create_inventory(
        self,
        caller: Profile,
        *,
        region: Any,
        item_type: Any,
        available_qty: Any,
    ) -> InventoryItem:
        """Create a new inventory row scoped to the caller's organisation."""
        require_role(caller, "ORGANISATION")
        if not caller.organisation_id:
            raise ForbiddenError("Caller does not belong to an organisation.")
        valid_region = validate_region(region)
        valid_item_type = validate_item_type(item_type)
        valid_qty = validate_initial_available_qty(available_qty)

        now = utc_now_str()
        item = InventoryItem(
            inventory_id=str(uuid4()),
            organisation_id=caller.organisation_id,
            region=valid_region,
            item_type=valid_item_type,
            available_qty=valid_qty,
            reserved_qty=0,
            created_at=now,
            updated_at=now,
        )
        saved = self._inventory_repo.create(item)
        log_event(
            "inventory_created",
            inventoryId=saved.inventory_id,
            organisationId=saved.organisation_id,
            region=saved.region,
            itemType=saved.item_type,
        )
        return saved

    def list_organisation_inventory(
        self,
        caller: Profile,
        *,
        limit: int | None = None,
        next_token: str | None = None,
    ) -> tuple[list[InventoryItem], str | None]:
        """List paginated inventory rows for the caller's organisation."""
        require_role(caller, "ORGANISATION")
        if not caller.organisation_id:
            raise ForbiddenError("Caller does not belong to an organisation.")
        page_limit = validate_limit(limit)
        items = self._inventory_repo.list_by_organisation(caller.organisation_id)
        return paginate_items(items, page_limit, next_token)

    def get_inventory(self, caller: Profile, inventory_id: str) -> InventoryItem:
        """Return an inventory row only to members of its owning organisation."""
        if caller.role != "ORGANISATION" or not caller.organisation_id:
            raise NotFoundError("Inventory record not found.")
        item = self._inventory_repo.get_by_id(inventory_id)
        if item is None or item.organisation_id != caller.organisation_id:
            raise NotFoundError("Inventory record not found.")
        return item

    def adjust_available_qty(
        self,
        caller: Profile,
        inventory_id: str,
        *,
        available_qty_delta: Any,
    ) -> InventoryItem:
        """Adjust unreserved `available_qty` atomically without altering `reserved_qty`."""
        require_role(caller, "ORGANISATION")
        with self._tx.atomic():
            if not caller.organisation_id:
                raise NotFoundError("Inventory record not found.")
            item = self._inventory_repo.get_by_id(inventory_id)
            if item is None or item.organisation_id != caller.organisation_id:
                raise NotFoundError("Inventory record not found.")
            delta = validate_available_qty_delta(available_qty_delta, item.available_qty)
            item.available_qty += delta
            item.updated_at = utc_now_str()
            saved = self._inventory_repo.save(item)
            log_event(
                "inventory_adjusted",
                inventoryId=saved.inventory_id,
                organisationId=saved.organisation_id,
                delta=delta,
                availableQty=saved.available_qty,
                reservedQty=saved.reserved_qty,
            )
            return saved
