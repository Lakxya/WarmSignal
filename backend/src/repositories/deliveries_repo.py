"""Deliveries repository interface and in-memory implementation."""

from __future__ import annotations

import copy
from typing import Protocol

from src.models import DeliveryAttempt
from src.repositories.transactions import InMemoryDataStore


class DeliveriesRepository(Protocol):
    """Repository interface for delivery attempt records."""

    def get_by_id(self, delivery_id: str) -> DeliveryAttempt | None: ...
    def create_if_absent(self, delivery: DeliveryAttempt) -> tuple[DeliveryAttempt, bool]: ...
    def save(self, delivery: DeliveryAttempt) -> DeliveryAttempt: ...
    def list_by_request(self, request_id: str) -> list[DeliveryAttempt]: ...
    def list_by_volunteer(self, volunteer_id: str) -> list[DeliveryAttempt]: ...
    def list_due_pending(self, now_utc_str: str) -> list[DeliveryAttempt]: ...


class InMemoryDeliveriesRepository:
    """In-memory implementation of DeliveriesRepository."""

    def __init__(self, store: InMemoryDataStore) -> None:
        self._store = store

    def get_by_id(self, delivery_id: str) -> DeliveryAttempt | None:
        with self._store.lock:
            delivery = self._store.deliveries.get(delivery_id)
            return copy.deepcopy(delivery) if delivery is not None else None

    def create_if_absent(self, delivery: DeliveryAttempt) -> tuple[DeliveryAttempt, bool]:
        with self._store.lock:
            existing = self._store.deliveries.get(delivery.delivery_id)
            if existing is not None:
                return copy.deepcopy(existing), False
            stored = copy.deepcopy(delivery)
            self._store.deliveries[stored.delivery_id] = stored
            return copy.deepcopy(stored), True

    def save(self, delivery: DeliveryAttempt) -> DeliveryAttempt:
        with self._store.lock:
            stored = copy.deepcopy(delivery)
            self._store.deliveries[stored.delivery_id] = stored
            return copy.deepcopy(stored)

    def list_by_request(self, request_id: str) -> list[DeliveryAttempt]:
        with self._store.lock:
            items = [
                copy.deepcopy(d)
                for d in self._store.deliveries.values()
                if d.request_id == request_id
            ]
        items.sort(key=lambda d: d.attempt_number)
        return items

    def list_by_volunteer(self, volunteer_id: str) -> list[DeliveryAttempt]:
        with self._store.lock:
            items = [
                copy.deepcopy(d)
                for d in self._store.deliveries.values()
                if d.volunteer_id == volunteer_id
            ]
        items.sort(key=lambda d: (d.created_at, d.delivery_id), reverse=True)
        return items

    def list_due_pending(self, now_utc_str: str) -> list[DeliveryAttempt]:
        with self._store.lock:
            items = [
                copy.deepcopy(d)
                for d in self._store.deliveries.values()
                if d.status == "PENDING_ACCEPTANCE" and d.expires_at <= now_utc_str
            ]
        items.sort(key=lambda d: (d.expires_at, d.delivery_id))
        return items
