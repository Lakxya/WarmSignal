"""Requests repository interface and in-memory implementation."""

from __future__ import annotations

import copy
from typing import Protocol

from src.models import SupplyRequest
from src.repositories.transactions import InMemoryDataStore


class RequestsRepository(Protocol):
    """Repository interface for resource requests."""

    def get_by_id(self, request_id: str) -> SupplyRequest | None: ...
    def create_if_absent(self, req: SupplyRequest) -> tuple[SupplyRequest, bool]: ...
    def save(self, req: SupplyRequest) -> SupplyRequest: ...
    def list_by_requester(self, requester_id: str) -> list[SupplyRequest]: ...
    def list_proposals_by_org(self, organisation_id: str) -> list[SupplyRequest]: ...
    def list_by_allocated_org(self, organisation_id: str, dispatch_status: str | None = None) -> list[SupplyRequest]: ...
    def list_by_dispatch_status(self, dispatch_status: str) -> list[SupplyRequest]: ...


class InMemoryRequestsRepository:
    """In-memory implementation of RequestsRepository."""

    def __init__(self, store: InMemoryDataStore) -> None:
        self._store = store

    def get_by_id(self, request_id: str) -> SupplyRequest | None:
        with self._store.lock:
            req = self._store.requests.get(request_id)
            return copy.deepcopy(req) if req is not None else None

    def create_if_absent(self, req: SupplyRequest) -> tuple[SupplyRequest, bool]:
        with self._store.lock:
            existing = self._store.requests.get(req.request_id)
            if existing is not None:
                return copy.deepcopy(existing), False
            stored = copy.deepcopy(req)
            self._store.requests[stored.request_id] = stored
            return copy.deepcopy(stored), True

    def save(self, req: SupplyRequest) -> SupplyRequest:
        with self._store.lock:
            stored = copy.deepcopy(req)
            self._store.requests[stored.request_id] = stored
            return copy.deepcopy(stored)

    def list_by_requester(self, requester_id: str) -> list[SupplyRequest]:
        with self._store.lock:
            items = [
                copy.deepcopy(r)
                for r in self._store.requests.values()
                if r.requester_id == requester_id
            ]
        items.sort(key=lambda r: (r.created_at, r.request_id), reverse=True)
        return items

    def list_proposals_by_org(self, organisation_id: str) -> list[SupplyRequest]:
        with self._store.lock:
            items = [
                copy.deepcopy(r)
                for r in self._store.requests.values()
                if r.status == "OPEN" and r.proposed_organisation_id == organisation_id
            ]
        items.sort(key=lambda r: (r.created_at, r.request_id), reverse=True)
        return items

    def list_by_allocated_org(self, organisation_id: str, dispatch_status: str | None = None) -> list[SupplyRequest]:
        with self._store.lock:
            items = [
                copy.deepcopy(r)
                for r in self._store.requests.values()
                if r.allocated_organisation_id == organisation_id
                and (dispatch_status is None or r.dispatch_status == dispatch_status)
            ]
        items.sort(key=lambda r: (r.updated_at, r.request_id), reverse=True)
        return items

    def list_by_dispatch_status(self, dispatch_status: str) -> list[SupplyRequest]:
        with self._store.lock:
            items = [
                copy.deepcopy(r)
                for r in self._store.requests.values()
                if r.dispatch_status == dispatch_status
            ]
        items.sort(key=lambda r: (r.updated_at, r.request_id))
        return items
