"""Inventory repository interface and in-memory implementation."""

from __future__ import annotations

import copy
from typing import Protocol

from src.models import InventoryItem
from src.repositories.transactions import InMemoryDataStore


class InventoryRepository(Protocol):
    """Repository interface for organisation inventory items."""

    def get_by_id(self, inventory_id: str) -> InventoryItem | None: ...
    def create(self, item: InventoryItem) -> InventoryItem: ...
    def save(self, item: InventoryItem) -> InventoryItem: ...
    def list_by_organisation(self, organisation_id: str) -> list[InventoryItem]: ...
    def list_by_region_item(self, region: str, item_type: str) -> list[InventoryItem]: ...


class InMemoryInventoryRepository:
    """In-memory implementation of InventoryRepository."""

    def __init__(self, store: InMemoryDataStore) -> None:
        self._store = store

    def get_by_id(self, inventory_id: str) -> InventoryItem | None:
        with self._store.lock:
            item = self._store.inventory.get(inventory_id)
            return copy.deepcopy(item) if item is not None else None

    def create(self, item: InventoryItem) -> InventoryItem:
        with self._store.lock:
            stored = copy.deepcopy(item)
            self._store.inventory[stored.inventory_id] = stored
            return copy.deepcopy(stored)

    def save(self, item: InventoryItem) -> InventoryItem:
        with self._store.lock:
            stored = copy.deepcopy(item)
            self._store.inventory[stored.inventory_id] = stored
            return copy.deepcopy(stored)

    def list_by_organisation(self, organisation_id: str) -> list[InventoryItem]:
        with self._store.lock:
            items = [
                copy.deepcopy(i)
                for i in self._store.inventory.values()
                if i.organisation_id == organisation_id
            ]
        items.sort(key=lambda i: (i.item_type, i.inventory_id))
        return items

    def list_by_region_item(self, region: str, item_type: str) -> list[InventoryItem]:
        with self._store.lock:
            items = [
                copy.deepcopy(i)
                for i in self._store.inventory.values()
                if i.region == region and i.item_type == item_type
            ]
        items.sort(key=lambda i: i.inventory_id)
        return items
