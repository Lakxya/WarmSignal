"""In-memory data store and atomic transaction coordinator."""

from __future__ import annotations

import copy
import threading
from contextlib import contextmanager
from typing import Iterator, Protocol

from src.models import DeliveryAttempt, InventoryItem, Profile, SupplyRequest


class TransactionManager(Protocol):
    """Abstraction for executing multi-repository updates atomically."""

    @contextmanager
    def atomic(self) -> Iterator[None]: ...


class NoOpTransactionManager:
    """No-op transaction context for single-table profile operations.

    Does not provide distributed transactions, multi-item atomicity, or rollback.
    """

    @contextmanager
    def atomic(self) -> Iterator[None]:
        yield


class InMemoryDataStore:
    """Central in-memory storage backing all repositories with transactional rollback."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.profiles: dict[str, Profile] = {}
        self.requests: dict[str, SupplyRequest] = {}
        self.inventory: dict[str, InventoryItem] = {}
        self.deliveries: dict[str, DeliveryAttempt] = {}

    def clear(self) -> None:
        """Reset all in-memory tables (used between tests)."""
        with self.lock:
            self.profiles.clear()
            self.requests.clear()
            self.inventory.clear()
            self.deliveries.clear()


class InMemoryTransactionManager:
    """RLock-guarded atomic transaction with snapshot rollback on failure."""

    def __init__(self, store: InMemoryDataStore) -> None:
        self._store = store
        self._depth = 0

    @contextmanager
    def atomic(self) -> Iterator[None]:
        with self._store.lock:
            is_outermost = self._depth == 0
            snapshot = None
            if is_outermost:
                snapshot = (
                    copy.deepcopy(self._store.profiles),
                    copy.deepcopy(self._store.requests),
                    copy.deepcopy(self._store.inventory),
                    copy.deepcopy(self._store.deliveries),
                )
            self._depth += 1
            try:
                yield
            except BaseException:
                if is_outermost and snapshot is not None:
                    self._store.profiles = snapshot[0]
                    self._store.requests = snapshot[1]
                    self._store.inventory = snapshot[2]
                    self._store.deliveries = snapshot[3]
                raise
            finally:
                self._depth -= 1
