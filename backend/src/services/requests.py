"""Request lifecycle service: creation, listing, access control, cancellation, and rematching."""

from __future__ import annotations

from typing import Any

from src.common.auth import require_coordinator, require_role
from src.common.errors import ConflictError, ForbiddenError, IllegalTransitionError, NotFoundError
from src.common.logging import log_event
from src.common.responses import paginate_items
from src.common.time import utc_now_str
from src.common.validation import (
    MAX_REJECTED_INVENTORY_IDS,
    validate_dispatch_status_filter,
    validate_item_type,
    validate_limit,
    validate_quantity,
    validate_region,
    validate_uuid,
)
from src.models import Profile, SupplyRequest
from src.repositories.deliveries_repo import DeliveriesRepository
from src.repositories.requests_repo import RequestsRepository
from src.repositories.transactions import TransactionManager
from src.services.matching import MatchingService
from src.services.transitions import validate_dispatch_transition, validate_request_transition


class RequestService:
    """Orchestrates requester and proposal workflows while delegating matching."""

    def __init__(
        self,
        requests_repo: RequestsRepository,
        deliveries_repo: DeliveriesRepository,
        matching_service: MatchingService,
        tx: TransactionManager,
    ) -> None:
        self._requests_repo = requests_repo
        self._deliveries_repo = deliveries_repo
        self._matching_service = matching_service
        self._tx = tx

    def create_request(
        self,
        caller: Profile,
        *,
        idempotency_key: str | None,
        region: Any,
        item_type: Any,
        quantity: Any,
    ) -> tuple[SupplyRequest, bool]:
        """Create an OPEN request idempotently and run matching without reserving stock.

        Returns `(request, created)` where `created=False` indicates an idempotent replay.
        """
        require_role(caller, "REQUESTER")
        request_id = validate_uuid(idempotency_key, "Idempotency-Key")
        valid_region = validate_region(region)
        valid_item_type = validate_item_type(item_type)
        valid_quantity = validate_quantity(quantity)

        with self._tx.atomic():
            existing = self._requests_repo.get_by_id(request_id)
            if existing is not None:
                if (
                    existing.requester_id != caller.user_id
                    or existing.region != valid_region
                    or existing.item_type != valid_item_type
                    or existing.quantity != valid_quantity
                ):
                    raise ConflictError("Idempotency-Key was already used for a different request.")
                return existing, False

            candidate = self._matching_service.find_best_candidate(
                region=valid_region,
                item_type=valid_item_type,
                quantity=valid_quantity,
            )
            now = utc_now_str()
            req = SupplyRequest(
                request_id=request_id,
                requester_id=caller.user_id,
                region=valid_region,
                item_type=valid_item_type,
                quantity=valid_quantity,
                status="OPEN",
                dispatch_status="READY",
                proposed_inventory_id=candidate.inventory_id if candidate else None,
                proposed_organisation_id=candidate.organisation_id if candidate else None,
                match_status="PENDING" if candidate else "UNMATCHED",
                created_at=now,
                updated_at=now,
            )
            saved, _ = self._requests_repo.create_if_absent(req)
            log_event(
                "request_created",
                requestId=saved.request_id,
                matchStatus=saved.match_status,
                proposedOrganisationId=saved.proposed_organisation_id,
            )
            return saved, True

    def list_my_requests(
        self,
        caller: Profile,
        *,
        limit: int | None = None,
        next_token: str | None = None,
    ) -> tuple[list[SupplyRequest], str | None]:
        """List requests created by the authenticated requester, newest first."""
        require_role(caller, "REQUESTER")
        page_limit = validate_limit(limit)
        items = self._requests_repo.list_by_requester(caller.user_id)
        return paginate_items(items, page_limit, next_token)

    def list_organisation_proposals(
        self,
        caller: Profile,
        *,
        limit: int | None = None,
        next_token: str | None = None,
    ) -> tuple[list[SupplyRequest], str | None]:
        """List open proposals targeted at the caller's organisation."""
        require_role(caller, "ORGANISATION")
        if not caller.organisation_id:
            raise ForbiddenError("Caller does not belong to an organisation.")
        page_limit = validate_limit(limit)
        items = self._requests_repo.list_proposals_by_org(caller.organisation_id)
        return paginate_items(items, page_limit, next_token)

    def list_organisation_dispatch(
        self,
        caller: Profile,
        *,
        dispatch_status: str | None = None,
        limit: int | None = None,
        next_token: str | None = None,
    ) -> tuple[list[SupplyRequest], str | None]:
        """List allocated requests for the caller's organisation, optionally filtered by dispatch status."""
        require_role(caller, "ORGANISATION")
        if not caller.organisation_id:
            raise ForbiddenError("Caller does not belong to an organisation.")
        status_filter = validate_dispatch_status_filter(dispatch_status)
        page_limit = validate_limit(limit)
        items = self._requests_repo.list_by_allocated_org(
            caller.organisation_id,
            dispatch_status=status_filter,
        )
        return paginate_items(items, page_limit, next_token)

    def get_request_for_caller(self, caller: Profile, request_id: str) -> SupplyRequest:
        """Return a request only if the caller has documented visibility on it."""
        req = self._requests_repo.get_by_id(request_id)
        if req is None:
            raise NotFoundError("Request not found.")

        if caller.role == "REQUESTER" and req.requester_id == caller.user_id:
            return req

        if (
            caller.role == "ORGANISATION"
            and caller.organisation_id
            and caller.organisation_id in {
                req.proposed_organisation_id,
                req.allocated_organisation_id,
            }
        ):
            return req

        if caller.role == "VOLUNTEER":
            attempts = self._deliveries_repo.list_by_request(request_id)
            if any(a.volunteer_id == caller.user_id for a in attempts):
                return req

        raise NotFoundError("Request not found.")

    def cancel_request(self, caller: Profile, request_id: str) -> SupplyRequest:
        """Cancel an OPEN request owned by the caller without touching inventory."""
        require_role(caller, "REQUESTER")
        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None or req.requester_id != caller.user_id:
                raise NotFoundError("Request not found.")
            if req.status != "OPEN":
                raise IllegalTransitionError("Requesters can only cancel OPEN requests.")

            validate_request_transition(req.status, "CANCELLED")
            validate_dispatch_transition(req.dispatch_status, "CANCELLED")
            req.status = "CANCELLED"
            req.dispatch_status = "CANCELLED"
            req.proposed_inventory_id = None
            req.proposed_organisation_id = None
            req.updated_at = utc_now_str()
            saved = self._requests_repo.save(req)
            log_event("request_cancelled", requestId=saved.request_id)
            return saved

    def rematch_request(self, caller: Profile, request_id: str) -> SupplyRequest:
        """Re-run matching for an OPEN + UNMATCHED request owned by the caller."""
        require_role(caller, "REQUESTER")
        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None or req.requester_id != caller.user_id:
                raise NotFoundError("Request not found.")
            if req.status != "OPEN" or req.match_status != "UNMATCHED":
                raise IllegalTransitionError("Re-matching is allowed only when status is OPEN and matchStatus is UNMATCHED.")

            candidate = self._matching_service.find_best_candidate(
                region=req.region,
                item_type=req.item_type,
                quantity=req.quantity,
                rejected_inventory_ids=req.rejected_inventory_ids,
            )
            req.proposed_inventory_id = candidate.inventory_id if candidate else None
            req.proposed_organisation_id = candidate.organisation_id if candidate else None
            req.match_status = "PENDING" if candidate else "UNMATCHED"
            req.updated_at = utc_now_str()
            saved = self._requests_repo.save(req)
            log_event(
                "request_rematched",
                requestId=saved.request_id,
                matchStatus=saved.match_status,
                proposedOrganisationId=saved.proposed_organisation_id,
            )
            return saved

    def reject_proposal(self, caller: Profile, request_id: str) -> SupplyRequest:
        """Dismiss the current proposal and re-run matching without touching inventory."""
        require_role(caller, "ORGANISATION")
        with self._tx.atomic():
            req = self._requests_repo.get_by_id(request_id)
            if req is None or not caller.organisation_id or req.proposed_organisation_id != caller.organisation_id:
                raise NotFoundError("Proposal not found.")
            require_coordinator(caller, req.proposed_organisation_id)

            if req.status != "OPEN" or req.match_status != "PENDING" or not req.proposed_inventory_id:
                raise IllegalTransitionError("Request does not have an open proposal to reject.")

            if req.proposed_inventory_id not in req.rejected_inventory_ids:
                if len(req.rejected_inventory_ids) >= MAX_REJECTED_INVENTORY_IDS:
                    raise ConflictError("Maximum rejected inventory proposals limit reached.")
                req.rejected_inventory_ids.append(req.proposed_inventory_id)

            candidate = self._matching_service.find_best_candidate(
                region=req.region,
                item_type=req.item_type,
                quantity=req.quantity,
                rejected_inventory_ids=req.rejected_inventory_ids,
            )
            req.proposed_inventory_id = candidate.inventory_id if candidate else None
            req.proposed_organisation_id = candidate.organisation_id if candidate else None
            req.match_status = "PENDING" if candidate else "UNMATCHED"
            req.updated_at = utc_now_str()
            saved = self._requests_repo.save(req)
            log_event(
                "proposal_rejected",
                requestId=saved.request_id,
                matchStatus=saved.match_status,
                proposedOrganisationId=saved.proposed_organisation_id,
            )
            return saved
