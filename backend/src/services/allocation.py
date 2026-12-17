"""Atomic inventory allocation and reservation release service."""

from __future__ import annotations

from src.common.auth import require_coordinator, require_role
from src.common.errors import (
    ConflictError,
    IllegalTransitionError,
    InsufficientStockError,
    NotFoundError,
    ProposalMismatchError,
    RequestNotOpenError,
)
from src.common.logging import log_event
from src.common.time import utc_now_str
from src.common.validation import validate_uuid
from src.models import DeliveryAttempt, Profile, SupplyRequest
from src.repositories.deliveries_repo import DeliveriesRepository
from src.repositories.inventory_repo import InventoryRepository
from src.repositories.profiles_repo import ProfilesRepository
from src.repositories.requests_repo import RequestsRepository
from src.repositories.transactions import TransactionManager
from src.services.assignment import AssignmentService
from src.services.notifications import NotificationService
from src.services.transitions import (
    validate_delivery_transition,
    validate_dispatch_transition,
    validate_request_transition,
    validate_volunteer_availability_transition,
)


class AllocationService:
    """Handles atomic coordinator allocation approval and reservation release."""

    def __init__(
        self,
        *,
        requests_repo: RequestsRepository,
        inventory_repo: InventoryRepository,
        deliveries_repo: DeliveriesRepository,
        profiles_repo: ProfilesRepository,
        tx: TransactionManager,
        assignment_service: AssignmentService,
        notifications: NotificationService,
    ) -> None:
        self._requests_repo = requests_repo
        self._inventory_repo = inventory_repo
        self._deliveries_repo = deliveries_repo
        self._profiles_repo = profiles_repo
        self._tx = tx
        self._assignment_service = assignment_service
        self._notifications = notifications

    def approve_allocation(
        self,
        caller: Profile,
        request_id: str,
        *,
        idempotency_key: str | None,
    ) -> tuple[SupplyRequest, DeliveryAttempt | None]:
        """Atomically reserve inventory for a proposed request, then run assignment separately."""
        require_role(caller, "ORGANISATION")
        valid_key = validate_uuid(idempotency_key, "Idempotency-Key")

        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None:
                raise NotFoundError("Request not found.")

            if (
                req.allocation_idempotency_key == valid_key
                and req.allocated_organisation_id == caller.organisation_id
            ):
                require_coordinator(caller, req.allocated_organisation_id)
                existing_delivery = (
                    self._deliveries_repo.get_by_id(req.active_delivery_id)
                    if req.active_delivery_id
                    else None
                )
                return req, existing_delivery

            if caller.organisation_id not in {req.proposed_organisation_id, req.allocated_organisation_id}:
                raise NotFoundError("Proposal not found.")

            target_org_id = req.proposed_organisation_id or req.allocated_organisation_id
            require_coordinator(caller, target_org_id)

            if req.allocation_idempotency_key is not None and req.allocation_idempotency_key != valid_key:
                raise ConflictError("Request has already been allocated with a different Idempotency-Key.")

            if req.status != "OPEN":
                raise RequestNotOpenError("Request is no longer open.")

            if not req.proposed_inventory_id or req.proposed_organisation_id != caller.organisation_id:
                raise ProposalMismatchError("Request does not have a valid proposal for your organisation.")

            inv = self._inventory_repo.get_by_id(req.proposed_inventory_id)
            if (
                inv is None
                or inv.organisation_id != req.proposed_organisation_id
                or inv.region != req.region
                or inv.item_type != req.item_type
            ):
                raise ProposalMismatchError("Proposed inventory no longer matches the request proposal.")

            if inv.available_qty < req.quantity:
                raise InsufficientStockError("Insufficient available stock to allocate this request.")

            validate_request_transition(req.status, "ALLOCATED")
            validate_dispatch_transition(req.dispatch_status, "ASSIGNING")

            now = utc_now_str()
            inv.available_qty -= req.quantity
            inv.reserved_qty += req.quantity
            inv.updated_at = now
            self._inventory_repo.save(inv)

            req.status = "ALLOCATED"
            req.dispatch_status = "ASSIGNING"
            req.match_status = "APPROVED"
            req.allocated_inventory_id = inv.inventory_id
            req.allocated_organisation_id = caller.organisation_id
            req.allocated_quantity = req.quantity
            req.allocation_idempotency_key = valid_key
            req.updated_at = now
            saved_req = self._requests_repo.save(req)

            log_event(
                "allocation_committed",
                requestId=saved_req.request_id,
                inventoryId=inv.inventory_id,
                organisationId=caller.organisation_id,
                allocatedQuantity=saved_req.allocated_quantity,
            )

        self._notifications.notify_safe(
            event_key=f"allocation_reserved:{saved_req.request_id}",
            event_type="ALLOCATION_RESERVED",
            request_id=saved_req.request_id,
            status="ALLOCATED",
            message=f"Reserved {saved_req.allocated_quantity} units for request {saved_req.request_id}.",
        )

        final_req, delivery = self._assignment_service.try_auto_assign(saved_req.request_id)
        return final_req, delivery

    def release_allocation(self, caller: Profile, request_id: str) -> SupplyRequest:
        """Release reserved inventory and cancel an ALLOCATED request before acceptance."""
        require_role(caller, "ORGANISATION")
        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None or req.allocated_organisation_id != caller.organisation_id:
                raise NotFoundError("Allocated request not found.")
            require_coordinator(caller, req.allocated_organisation_id)

            if req.status != "ALLOCATED":
                raise IllegalTransitionError("Only ALLOCATED requests can be released.")

            now = utc_now_str()
            if req.active_delivery_id is not None:
                active_del = self._deliveries_repo.get_by_id(req.active_delivery_id)
                if active_del is not None:
                    if active_del.status in {"ACCEPTED", "IN_TRANSIT", "DELIVERED"}:
                        raise IllegalTransitionError(
                            "Cannot release allocation once a volunteer has accepted or delivered."
                        )
                    if active_del.status == "PENDING_ACCEPTANCE":
                        validate_delivery_transition("PENDING_ACCEPTANCE", "CANCELLED")
                        active_del.status = "CANCELLED"
                        active_del.updated_at = now
                        self._deliveries_repo.save(active_del)

                        volunteer = self._profiles_repo.get_by_user_id(active_del.volunteer_id)
                        if volunteer is not None and volunteer.current_assignment_id == active_del.delivery_id:
                            validate_volunteer_availability_transition(volunteer.availability, "AVAILABLE")
                            volunteer.availability = "AVAILABLE"
                            volunteer.current_assignment_id = None
                            volunteer.updated_at = now
                            self._profiles_repo.save(volunteer)

            inv = self._inventory_repo.get_by_id(req.allocated_inventory_id or "")
            allocated_qty = req.allocated_quantity or 0
            if inv is None or inv.reserved_qty < allocated_qty:
                raise ConflictError("Allocated inventory reservation is inconsistent.")

            inv.available_qty += allocated_qty
            inv.reserved_qty -= allocated_qty
            inv.updated_at = now
            self._inventory_repo.save(inv)

            validate_request_transition(req.status, "CANCELLED")
            validate_dispatch_transition(req.dispatch_status, "CANCELLED")
            req.status = "CANCELLED"
            req.dispatch_status = "CANCELLED"
            req.updated_at = now
            saved_req = self._requests_repo.save(req)

            log_event(
                "allocation_released",
                requestId=saved_req.request_id,
                inventoryId=inv.inventory_id,
                returnedQuantity=allocated_qty,
            )
            return saved_req
