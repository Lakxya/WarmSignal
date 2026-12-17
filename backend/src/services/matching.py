"""Matching algorithm that proposes (never reserves) suitable inventory."""

from __future__ import annotations

from typing import Iterable

from src.models import InventoryItem
from src.repositories.inventory_repo import InventoryRepository


class MatchingService:
    """Selects the best inventory candidate for a request without reserving stock."""

    def __init__(self, inventory_repo: InventoryRepository) -> None:
        self._inventory_repo = inventory_repo

    def find_best_candidate(
        self,
        *,
        region: str,
        item_type: str,
        quantity: int,
        rejected_inventory_ids: Iterable[str] = (),
    ) -> InventoryItem | None:
        """Return the matching inventory row with largest `available_qty`, breaking ties by `inventory_id` asc."""
        rejected = set(rejected_inventory_ids)
        rows = self._inventory_repo.list_by_region_item(region, item_type)
        eligible = [
            row
            for row in rows
            if row.available_qty >= quantity and row.inventory_id not in rejected
        ]
        if not eligible:
            return None
        eligible.sort(key=lambda row: (-row.available_qty, row.inventory_id))
        return eligible[0]
