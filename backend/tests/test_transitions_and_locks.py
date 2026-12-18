"""Tests for state transition tables, volunteer assignment locks, and edge-case validations."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.common.errors import IllegalTransitionError
from src.services.transitions import (
    validate_delivery_transition,
    validate_dispatch_transition,
    validate_request_transition,
    validate_volunteer_availability_transition,
)
from tests.conftest import auth_header, new_uuid


def test_illegal_state_transitions_raise() -> None:
    with pytest.raises(IllegalTransitionError):
        validate_request_transition("FULFILLED", "CANCELLED")
    with pytest.raises(IllegalTransitionError):
        validate_request_transition("CANCELLED", "OPEN")
    with pytest.raises(IllegalTransitionError):
        validate_dispatch_transition("COMPLETED", "ASSIGNING")
    with pytest.raises(IllegalTransitionError):
        validate_delivery_transition("DELIVERED", "CANCELLED")
    with pytest.raises(IllegalTransitionError):
        validate_delivery_transition("EXPIRED", "ACCEPTED")
    with pytest.raises(IllegalTransitionError):
        validate_volunteer_availability_transition("OFFERED", "UNAVAILABLE")


def test_volunteer_cannot_receive_conflicting_active_assignments(
    client: TestClient,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")
    bootstrap_profile("vol-only", "Volunteer", "Only Volunteer", "BHOPAL")

    client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 50},
    )

    req1 = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()
    req2 = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()

    alloc1 = client.post(
        f"/requests/{req1['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    assert alloc1["assignment"]["volunteerId"] == "vol-only"

    # Second request cannot steal vol-only while vol-only is OFFERED
    alloc2 = client.post(
        f"/requests/{req2['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    assert alloc2["assignment"] is None
    assert alloc2["request"]["dispatchStatus"] == "NEEDS_COORDINATOR"
    assert alloc2["request"]["assignmentBlockReason"] == "NO_ELIGIBLE_VOLUNTEER"

    # Manual assignment of locked volunteer must fail with 409 VOLUNTEER_UNAVAILABLE
    manual_conflict = client.post(
        f"/requests/{req2['requestId']}/assignments",
        headers=org_headers,
        json={"volunteerId": "vol-only"},
    )
    assert manual_conflict.status_code == 409
    assert manual_conflict.json()["error"] == "VOLUNTEER_UNAVAILABLE"


def test_direct_accepted_to_delivered_and_completed_delivery_immutable(
    client: TestClient,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    vol_headers = auth_header("vol-1", "Volunteer")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")
    bootstrap_profile("vol-1", "Volunteer", "Rohan", "BHOPAL")

    client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "FOOD_PACKS", "availableQty": 20},
    )
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "FOOD_PACKS", "quantity": 5},
    ).json()
    alloc = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    del_id = alloc["assignment"]["deliveryId"]

    assert client.post(f"/deliveries/{del_id}/accept", headers=vol_headers).status_code == 200
    # Complete directly from ACCEPTED without calling /start
    deliver_res = client.post(f"/deliveries/{del_id}/deliver", headers=vol_headers)
    assert deliver_res.status_code == 200
    assert deliver_res.json()["delivery"]["status"] == "DELIVERED"

    # Completed delivery cannot be declined, started, or released
    assert client.post(f"/deliveries/{del_id}/decline", headers=vol_headers).status_code == 409
    assert client.post(f"/deliveries/{del_id}/start", headers=vol_headers).status_code == 409
    assert client.post(f"/requests/{req['requestId']}/allocation/release", headers=org_headers).status_code == 409
    assert client.post(f"/requests/{req['requestId']}/cancel", headers=req_headers).status_code == 409
