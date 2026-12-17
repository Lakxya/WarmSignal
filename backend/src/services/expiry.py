"""Callable local expiry and reassignment recovery service."""

from __future__ import annotations

from dataclasses import dataclass

from src.common.logging import log_event
from src.common.time import utc_now_str
from src.repositories.deliveries_repo import DeliveriesRepository
from src.repositories.profiles_repo import ProfilesRepository
from src.repositories.requests_repo import RequestsRepository
from src.repositories.transactions import TransactionManager
from src.services.assignment import AssignmentService
from src.services.transitions import (
    validate_delivery_transition,
    validate_volunteer_availability_transition,
)


@dataclass(frozen=True)
class ExpiryRunSummary:
    """Summary metrics from a single callable expiry pass."""

    expired_count: int
    reassigned_count: int
    blocked_count: int
    recovered_count: int


class ExpiryService:
    """Processes expired pending assignment offers and recovers ASSIGNING requests."""

    def __init__(
        self,
        *,
        deliveries_repo: DeliveriesRepository,
        profiles_repo: ProfilesRepository,
        requests_repo: RequestsRepository,
        tx: TransactionManager,
        assignment_service: AssignmentService,
    ) -> None:
        self._deliveries_repo = deliveries_repo
        self._profiles_repo = profiles_repo
        self._requests_repo = requests_repo
        self._tx = tx
        self._assignment_service = assignment_service

    def run_expiry_pass(self) -> ExpiryRunSummary:
        """Expire due offers, release volunteer locks, and trigger reassignment/recovery.

        Inventory quantities are never modified by expiry or reassignment.
        """
        now = utc_now_str()
        expired_count = 0
        reassigned_count = 0
        blocked_count = 0
        recovered_count = 0

        due_offers = self._deliveries_repo.list_due_pending(now)
        for due in due_offers:
            expired_here = False
            with self._tx.atomic():
                delivery = self._deliveries_repo.get_by_id(due.delivery_id)
                if (
                    delivery is None
                    or delivery.status != "PENDING_ACCEPTANCE"
                    or delivery.expires_at > now
                ):
                    continue

                validate_delivery_transition("PENDING_ACCEPTANCE", "EXPIRED")
                delivery.status = "EXPIRED"
                delivery.updated_at = now
                self._deliveries_repo.save(delivery)
                expired_here = True

                volunteer = self._profiles_repo.get_by_user_id(delivery.volunteer_id)
                if volunteer is not None and volunteer.current_assignment_id == delivery.delivery_id:
                    validate_volunteer_availability_transition(volunteer.availability, "AVAILABLE")
                    volunteer.availability = "AVAILABLE"
                    volunteer.current_assignment_id = None
                    volunteer.updated_at = now
                    self._profiles_repo.save(volunteer)

                log_event(
                    "offer_expired",
                    deliveryId=delivery.delivery_id,
                    requestId=delivery.request_id,
                    attemptNumber=delivery.attempt_number,
                )

            if expired_here:
                expired_count += 1
                req = self._requests_repo.get_by_id(due.request_id)
                if (
                    req is not None
                    and req.status == "ALLOCATED"
                    and req.active_delivery_id == due.delivery_id
                ):
                    updated_req, next_del = self._assignment_service.try_auto_assign(req.request_id)
                    if next_del is not None and next_del.delivery_id != due.delivery_id:
                        reassigned_count += 1
                    elif updated_req.dispatch_status == "NEEDS_COORDINATOR":
                        blocked_count += 1

        assigning_requests = self._requests_repo.list_by_dispatch_status("ASSIGNING")
        for req in assigning_requests:
            if req.status != "ALLOCATED":
                continue

            needs_recovery = False
            if req.active_delivery_id is None:
                needs_recovery = True
            else:
                active_del = self._deliveries_repo.get_by_id(req.active_delivery_id)
                if active_del is None or active_del.status in {"EXPIRED", "DECLINED"}:
                    needs_recovery = True

            if not needs_recovery:
                continue

            updated_req, next_del = self._assignment_service.try_auto_assign(req.request_id)
            recovered_count += 1
            if next_del is not None and next_del.delivery_id != req.active_delivery_id:
                reassigned_count += 1
            elif updated_req.dispatch_status == "NEEDS_COORDINATOR":
                blocked_count += 1

        return ExpiryRunSummary(
            expired_count=expired_count,
            reassigned_count=reassigned_count,
            blocked_count=blocked_count,
            recovered_count=recovered_count,
        )
