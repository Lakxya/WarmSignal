"""Local in-memory notification abstraction with idempotent event deduplication."""

from __future__ import annotations

import copy
import logging
import threading
from typing import Protocol

from src.common.logging import log_event
from src.common.time import utc_now_str
from src.models import NotificationEvent
from src.repositories.requests_repo import RequestsRepository
from src.repositories.transactions import TransactionManager


class NotificationPublisher(Protocol):
    """Interface for operational notification publishing."""

    def notify(
        self,
        *,
        event_key: str,
        event_type: str,
        request_id: str,
        status: str,
        message: str,
    ) -> bool: ...

    def list_events(self) -> list[NotificationEvent]: ...
    def clear(self) -> None: ...


class NotificationService:
    """Stores notification events in memory and deduplicates via `lastNotifiedEventKey`."""

    def __init__(self, requests_repo: RequestsRepository, tx: TransactionManager) -> None:
        self._requests_repo = requests_repo
        self._tx = tx
        self._lock = threading.RLock()
        self._events: list[NotificationEvent] = []

    def notify(
        self,
        *,
        event_key: str,
        event_type: str,
        request_id: str,
        status: str,
        message: str,
    ) -> bool:
        """Record a notification event once per `event_key` after state has committed.

        Returns True when a new event was recorded, False when deduplicated.
        """
        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None or req.last_notified_event_key == event_key:
                return False
            req.last_notified_event_key = event_key
            self._requests_repo.save(req)

        event = NotificationEvent(
            event_key=event_key,
            event_type=event_type,
            request_id=request_id,
            status=status,
            message=message,
            created_at=utc_now_str(),
        )
        with self._lock:
            self._events.append(event)
        log_event(
            "notification_emitted",
            eventType=event_type,
            eventKey=event_key,
            requestId=request_id,
            status=status,
        )
        return True

    def notify_safe(
        self,
        *,
        event_key: str,
        event_type: str,
        request_id: str,
        status: str,
        message: str,
    ) -> bool:
        """Best-effort notification wrapper that logs errors without reverting committed state."""
        try:
            return self.notify(
                event_key=event_key,
                event_type=event_type,
                request_id=request_id,
                status=status,
                message=message,
            )
        except Exception as exc:  # pragma: no cover - defensive guard verified in tests
            log_event(
                "notification_failed",
                level=logging.WARNING,
                eventType=event_type,
                eventKey=event_key,
                requestId=request_id,
                error=str(exc),
            )
            return False

    def list_events(self) -> list[NotificationEvent]:
        """Return copies of all recorded notification events."""
        with self._lock:
            return copy.deepcopy(self._events)

    def clear(self) -> None:
        """Clear recorded events (used between tests)."""
        with self._lock:
            self._events.clear()
