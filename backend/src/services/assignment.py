"""Volunteer assignment and delivery lifecycle service."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from src.common.auth import require_coordinator, require_profile_region, require_role
from src.common.errors import (
    AssignmentExpiredError,
    AttemptLimitError,
    ConflictError,
    ForbiddenError,
    IllegalTransitionError,
    NotFoundError,
    VolunteerUnavailableError,
)
from src.common.logging import log_event
from src.common.responses import paginate_items
from src.common.time import (
    ASSIGNMENT_ACCEPT_MINUTES,
    add_minutes_str,
    parse_utc,
    utc_now,
    utc_now_str,
)
from src.common.validation import (
    MAX_ASSIGNMENT_ATTEMPTS,
    validate_limit,
    validate_volunteer_id,
)
from src.models import DeliveryAttempt, Profile, SupplyRequest
from src.repositories.deliveries_repo import DeliveriesRepository
from src.repositories.inventory_repo import InventoryRepository
from src.repositories.profiles_repo import ProfilesRepository
from src.repositories.requests_repo import RequestsRepository
from src.repositories.transactions import TransactionManager
from src.services.notifications import NotificationService
from src.services.transitions import (
    validate_delivery_transition,
    validate_dispatch_transition,
    validate_request_transition,
    validate_volunteer_availability_transition,
)


class AssignmentService:
    """Manages volunteer selection, assignment offers, acceptance, decline, and delivery completion."""

    def __init__(
        self,
        *,
        profiles_repo: ProfilesRepository,
        requests_repo: RequestsRepository,
        inventory_repo: InventoryRepository,
        deliveries_repo: DeliveriesRepository,
        tx: TransactionManager,
        notifications: NotificationService,
    ) -> None:
        self._profiles_repo = profiles_repo
        self._requests_repo = requests_repo
        self._inventory_repo = inventory_repo
        self._deliveries_repo = deliveries_repo
        self._tx = tx
        self._notifications = notifications

    def _create_attempt_in_tx(
        self,
        req: SupplyRequest,
        volunteer: Profile,
        now: str,
    ) -> tuple[SupplyRequest, DeliveryAttempt]:
        """Create a new delivery attempt and lock the volunteer inside an active transaction."""
        if req.status != "ALLOCATED":
            raise IllegalTransitionError("Request must be ALLOCATED to create an assignment attempt.")
        if req.attempt_count >= MAX_ASSIGNMENT_ATTEMPTS:
            raise AttemptLimitError("Maximum 3 assignment attempts reached.")
        if volunteer.user_id in req.attempted_volunteer_ids:
            raise VolunteerUnavailableError("Volunteer has already been attempted for this request.")
        if (
            volunteer.role != "VOLUNTEER"
            or volunteer.region != req.region
            or volunteer.availability != "AVAILABLE"
            or volunteer.current_assignment_id is not None
        ):
            raise VolunteerUnavailableError("Volunteer is not available for this assignment.")

        if req.dispatch_status != "ASSIGNING":
            validate_dispatch_transition(req.dispatch_status, "ASSIGNING")

        delivery_id = str(uuid4())
        attempt_number = req.attempt_count + 1
        expires_at = add_minutes_str(parse_utc(now), ASSIGNMENT_ACCEPT_MINUTES)

        validate_volunteer_availability_transition(volunteer.availability, "OFFERED")
        volunteer.availability = "OFFERED"
        volunteer.current_assignment_id = delivery_id
        volunteer.updated_at = now
        self._profiles_repo.save(volunteer)

        req.dispatch_status = "ASSIGNING"
        req.assignment_block_reason = None
        req.attempt_count = attempt_number
        req.attempted_volunteer_ids.append(volunteer.user_id)
        req.active_delivery_id = delivery_id
        req.updated_at = now
        saved_req = self._requests_repo.save(req)

        delivery = DeliveryAttempt(
            delivery_id=delivery_id,
            request_id=req.request_id,
            inventory_id=req.allocated_inventory_id or "",
            organisation_id=req.allocated_organisation_id or "",
            volunteer_id=volunteer.user_id,
            attempt_number=attempt_number,
            status="PENDING_ACCEPTANCE",
            quantity=req.allocated_quantity or req.quantity,
            region=req.region,
            item_type=req.item_type,
            expires_at=expires_at,
            created_at=now,
            updated_at=now,
        )
        saved_delivery, _ = self._deliveries_repo.create_if_absent(delivery)
        log_event(
            "assignment_created",
            requestId=saved_req.request_id,
            deliveryId=saved_delivery.delivery_id,
            attemptNumber=attempt_number,
            volunteerId=volunteer.user_id,
            expiresAt=expires_at,
        )
        return saved_req, saved_delivery

    def try_auto_assign(self, request_id: str) -> tuple[SupplyRequest, DeliveryAttempt | None]:
        """Attempt automatic volunteer assignment for an ALLOCATED request without touching inventory."""
        intervention_event: tuple[str, str, int] | None = None

        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None:
                raise NotFoundError("Request not found.")
            if req.status != "ALLOCATED":
                return req, None

            if req.active_delivery_id is not None:
                active_del = self._deliveries_repo.get_by_id(req.active_delivery_id)
                if active_del is not None and active_del.status in {
                    "PENDING_ACCEPTANCE",
                    "ACCEPTED",
                    "IN_TRANSIT",
                    "DELIVERED",
                }:
                    return req, active_del

            if req.dispatch_status == "NEEDS_COORDINATOR":
                return req, None

            now = utc_now_str()
            if req.attempt_count >= MAX_ASSIGNMENT_ATTEMPTS:
                validate_dispatch_transition(req.dispatch_status, "NEEDS_COORDINATOR")
                req.dispatch_status = "NEEDS_COORDINATOR"
                req.assignment_block_reason = "ATTEMPT_LIMIT"
                req.updated_at = now
                saved_req = self._requests_repo.save(req)
                log_event(
                    "assignment_blocked",
                    requestId=saved_req.request_id,
                    reason="ATTEMPT_LIMIT",
                    attemptCount=saved_req.attempt_count,
                )
                intervention_event = (saved_req.request_id, "ATTEMPT_LIMIT", saved_req.attempt_count)
                delivery = None
            else:
                candidates = self._profiles_repo.find_available_volunteers(
                    req.region,
                    exclude_ids=set(req.attempted_volunteer_ids),
                )
                if not candidates:
                    validate_dispatch_transition(req.dispatch_status, "NEEDS_COORDINATOR")
                    req.dispatch_status = "NEEDS_COORDINATOR"
                    req.assignment_block_reason = "NO_ELIGIBLE_VOLUNTEER"
                    req.updated_at = now
                    saved_req = self._requests_repo.save(req)
                    log_event(
                        "assignment_blocked",
                        requestId=saved_req.request_id,
                        reason="NO_ELIGIBLE_VOLUNTEER",
                        attemptCount=saved_req.attempt_count,
                    )
                    intervention_event = (saved_req.request_id, "NO_ELIGIBLE_VOLUNTEER", saved_req.attempt_count)
                    delivery = None
                else:
                    saved_req, delivery = self._create_attempt_in_tx(req, candidates[0], now)

        if intervention_event is not None:
            req_id, reason, attempts = intervention_event
            self._notifications.notify_safe(
                event_key=f"coordinator_intervention:{req_id}:{reason}:{attempts}",
                event_type="COORDINATOR_INTERVENTION",
                request_id=req_id,
                status="NEEDS_COORDINATOR",
                message=f"Request {req_id} requires coordinator intervention ({reason}).",
            )

        return saved_req, delivery

    def manual_assign(
        self,
        caller: Profile,
        request_id: str,
        *,
        volunteer_id: Any,
    ) -> DeliveryAttempt:
        """Allow an organisation coordinator to manually assign an eligible volunteer."""
        require_role(caller, "ORGANISATION")
        valid_volunteer_id = validate_volunteer_id(volunteer_id)

        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None or req.allocated_organisation_id != caller.organisation_id:
                raise NotFoundError("Allocated request not found.")
            require_coordinator(caller, req.allocated_organisation_id)

            if req.attempt_count >= MAX_ASSIGNMENT_ATTEMPTS:
                raise AttemptLimitError("Maximum 3 assignment attempts reached.")
            if (
                req.status != "ALLOCATED"
                or req.dispatch_status != "NEEDS_COORDINATOR"
                or req.assignment_block_reason != "NO_ELIGIBLE_VOLUNTEER"
            ):
                raise IllegalTransitionError(
                    "Manual assignment is allowed only when dispatch is NEEDS_COORDINATOR due to NO_ELIGIBLE_VOLUNTEER."
                )

            volunteer = self._profiles_repo.get_by_user_id(valid_volunteer_id)
            if volunteer is None:
                raise VolunteerUnavailableError("Selected volunteer is unavailable or ineligible.")

            _, delivery = self._create_attempt_in_tx(req, volunteer, utc_now_str())
            return delivery

    def list_attempts_for_request(self, caller: Profile, request_id: str) -> list[DeliveryAttempt]:
        """Return ordered delivery attempts for callers authorized to view the request."""
        req = self._requests_repo.get_by_id(request_id)
        if req is None:
            raise NotFoundError("Request not found.")

        attempts = self._deliveries_repo.list_by_request(request_id)
        if caller.role == "REQUESTER" and req.requester_id == caller.user_id:
            return attempts
        if caller.role == "ORGANISATION" and caller.organisation_id in {
            req.proposed_organisation_id,
            req.allocated_organisation_id,
        }:
            return attempts
        if caller.role == "VOLUNTEER" and any(a.volunteer_id == caller.user_id for a in attempts):
            return attempts
        raise NotFoundError("Request not found.")

    def list_my_assignments(
        self,
        caller: Profile,
        *,
        limit: int | None = None,
        next_token: str | None = None,
    ) -> tuple[list[DeliveryAttempt], str | None]:
        """List paginated delivery attempts assigned to the authenticated volunteer."""
        require_role(caller, "VOLUNTEER")
        page_limit = validate_limit(limit)
        items = self._deliveries_repo.list_by_volunteer(caller.user_id)
        return paginate_items(items, page_limit, next_token)

    def get_delivery_for_caller(self, caller: Profile, delivery_id: str) -> DeliveryAttempt:
        """Return delivery details only to the assigned volunteer, org member, or owning requester."""
        delivery = self._deliveries_repo.get_by_id(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")

        if caller.role == "VOLUNTEER" and delivery.volunteer_id == caller.user_id:
            return delivery
        if caller.role == "ORGANISATION" and delivery.organisation_id == caller.organisation_id:
            return delivery
        if caller.role == "REQUESTER":
            req = self._requests_repo.get_by_id(delivery.request_id)
            if req is not None and req.requester_id == caller.user_id:
                return delivery

        raise NotFoundError("Delivery not found.")

    def accept_delivery(self, caller: Profile, delivery_id: str) -> DeliveryAttempt:
        """Accept a PENDING_ACCEPTANCE delivery offer before `expiresAt`."""
        require_role(caller, "VOLUNTEER")
        require_profile_region(caller)
        with self._tx.atomic():
            delivery = self._deliveries_repo.get_by_id(delivery_id)
            if delivery is None or delivery.volunteer_id != caller.user_id:
                raise NotFoundError("Delivery not found.")
            if delivery.status == "ACCEPTED":
                return delivery
            if delivery.status != "PENDING_ACCEPTANCE":
                raise IllegalTransitionError(f"Cannot accept delivery in {delivery.status} state.")

            now_dt = utc_now()
            if parse_utc(delivery.expires_at) <= now_dt:
                raise AssignmentExpiredError("The 15-minute assignment acceptance window has expired.")

            volunteer = self._profiles_repo.get_by_user_id(caller.user_id)
            if (
                volunteer is None
                or volunteer.current_assignment_id != delivery.delivery_id
                or volunteer.availability != "OFFERED"
            ):
                raise ConflictError("Volunteer assignment lock no longer matches this offer.")

            validate_delivery_transition("PENDING_ACCEPTANCE", "ACCEPTED")
            validate_volunteer_availability_transition("OFFERED", "ASSIGNED")

            now = utc_now_str()
            delivery.status = "ACCEPTED"
            delivery.updated_at = now
            saved_delivery = self._deliveries_repo.save(delivery)

            volunteer.availability = "ASSIGNED"
            volunteer.updated_at = now
            self._profiles_repo.save(volunteer)

            log_event(
                "delivery_accepted",
                deliveryId=saved_delivery.delivery_id,
                requestId=saved_delivery.request_id,
                volunteerId=caller.user_id,
            )
            return saved_delivery

    def decline_delivery(
        self,
        caller: Profile,
        delivery_id: str,
    ) -> tuple[DeliveryAttempt, SupplyRequest, DeliveryAttempt | None]:
        """Decline a PENDING_ACCEPTANCE offer, release the volunteer lock, and trigger reassignment."""
        require_role(caller, "VOLUNTEER")
        with self._tx.atomic():
            delivery = self._deliveries_repo.get_by_id(delivery_id)
            if delivery is None or delivery.volunteer_id != caller.user_id:
                raise NotFoundError("Delivery not found.")
            req = self._requests_repo.get_by_id(delivery.request_id)
            if req is None:
                raise NotFoundError("Parent request not found.")

            if delivery.status == "DECLINED":
                next_del = (
                    self._deliveries_repo.get_by_id(req.active_delivery_id)
                    if req.active_delivery_id and req.active_delivery_id != delivery.delivery_id
                    else None
                )
                return delivery, req, next_del

            if delivery.status != "PENDING_ACCEPTANCE":
                raise IllegalTransitionError(f"Cannot decline delivery in {delivery.status} state.")

            validate_delivery_transition("PENDING_ACCEPTANCE", "DECLINED")
            now = utc_now_str()
            delivery.status = "DECLINED"
            delivery.updated_at = now
            saved_delivery = self._deliveries_repo.save(delivery)

            volunteer = self._profiles_repo.get_by_user_id(caller.user_id)
            if volunteer is not None and volunteer.current_assignment_id == delivery.delivery_id:
                validate_volunteer_availability_transition(volunteer.availability, "AVAILABLE")
                volunteer.availability = "AVAILABLE"
                volunteer.current_assignment_id = None
                volunteer.updated_at = now
                self._profiles_repo.save(volunteer)

            log_event(
                "delivery_declined",
                deliveryId=saved_delivery.delivery_id,
                requestId=saved_delivery.request_id,
                volunteerId=caller.user_id,
            )

        if req.status == "ALLOCATED" and req.active_delivery_id == delivery_id:
            updated_req, next_delivery = self.try_auto_assign(delivery.request_id)
            return saved_delivery, updated_req, next_delivery

        return saved_delivery, req, None

    def start_delivery(self, caller: Profile, delivery_id: str) -> DeliveryAttempt:
        """Move an ACCEPTED delivery to IN_TRANSIT."""
        require_role(caller, "VOLUNTEER")
        with self._tx.atomic():
            delivery = self._deliveries_repo.get_by_id(delivery_id)
            if delivery is None or delivery.volunteer_id != caller.user_id:
                raise NotFoundError("Delivery not found.")
            if delivery.status == "IN_TRANSIT":
                return delivery
            if delivery.status != "ACCEPTED":
                raise IllegalTransitionError("Delivery must be ACCEPTED before starting transit.")

            validate_delivery_transition("ACCEPTED", "IN_TRANSIT")
            delivery.status = "IN_TRANSIT"
            delivery.updated_at = utc_now_str()
            saved = self._deliveries_repo.save(delivery)
            log_event(
                "delivery_in_transit",
                deliveryId=saved.delivery_id,
                requestId=saved.request_id,
            )
            return saved

    def complete_delivery(self, caller: Profile, delivery_id: str) -> tuple[DeliveryAttempt, SupplyRequest]:
        """Complete delivery from ACCEPTED or IN_TRANSIT, releasing reserved stock once."""
        completed_now = False
        with self._tx.atomic():
            delivery = self._deliveries_repo.get_by_id(delivery_id)
            if delivery is None:
                raise NotFoundError("Delivery not found.")

            if caller.role == "VOLUNTEER":
                if delivery.volunteer_id != caller.user_id:
                    raise NotFoundError("Delivery not found.")
            elif caller.role == "ORGANISATION":
                if delivery.organisation_id != caller.organisation_id:
                    raise NotFoundError("Delivery not found.")
                require_coordinator(caller, delivery.organisation_id)
            else:
                raise ForbiddenError("Only the assigned volunteer or organisation coordinator can complete delivery.")

            req = self._requests_repo.get_by_id(delivery.request_id)
            if req is None:
                raise NotFoundError("Parent request not found.")

            if delivery.status == "DELIVERED":
                return delivery, req

            if delivery.status not in {"ACCEPTED", "IN_TRANSIT"}:
                raise IllegalTransitionError(f"Cannot complete delivery in {delivery.status} state.")

            if req.status != "ALLOCATED" or req.active_delivery_id != delivery.delivery_id:
                raise ConflictError("Parent request is not in an active ALLOCATED state for this delivery.")

            inv = self._inventory_repo.get_by_id(req.allocated_inventory_id or "")
            allocated_qty = req.allocated_quantity or 0
            if inv is None or inv.reserved_qty < allocated_qty:
                raise ConflictError("Allocated inventory reservation is inconsistent.")

            volunteer = self._profiles_repo.get_by_user_id(delivery.volunteer_id)
            if volunteer is None or volunteer.current_assignment_id != delivery.delivery_id:
                raise ConflictError("Volunteer lock does not match this delivery.")

            validate_delivery_transition(delivery.status, "DELIVERED")
            validate_request_transition(req.status, "FULFILLED")
            validate_dispatch_transition(req.dispatch_status, "COMPLETED")
            validate_volunteer_availability_transition(volunteer.availability, "AVAILABLE")

            now = utc_now_str()
            delivery.status = "DELIVERED"
            delivery.updated_at = now
            saved_delivery = self._deliveries_repo.save(delivery)

            volunteer.availability = "AVAILABLE"
            volunteer.current_assignment_id = None
            volunteer.updated_at = now
            self._profiles_repo.save(volunteer)

            inv.reserved_qty -= allocated_qty
            inv.updated_at = now
            self._inventory_repo.save(inv)

            req.status = "FULFILLED"
            req.dispatch_status = "COMPLETED"
            req.updated_at = now
            saved_req = self._requests_repo.save(req)
            completed_now = True

            log_event(
                "delivery_completed",
                deliveryId=saved_delivery.delivery_id,
                requestId=saved_req.request_id,
                allocatedQuantity=allocated_qty,
                reservedQtyAfter=inv.reserved_qty,
            )

        if completed_now:
            self._notifications.notify_safe(
                event_key=f"delivery_completed:{saved_req.request_id}:{saved_delivery.delivery_id}",
                event_type="DELIVERY_COMPLETED",
                request_id=saved_req.request_id,
                status="FULFILLED",
                message=f"Request {saved_req.request_id} fulfilled by delivery {saved_delivery.delivery_id}.",
            )

        return saved_delivery, saved_req
