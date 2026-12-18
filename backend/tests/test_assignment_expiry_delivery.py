"""Tests for volunteer assignment, decline, expiry, 3-attempt limit, delivery completion, and notifications."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.container import AppContainer
from tests.conftest import auth_header, new_uuid


def test_accept_deadline_decline_reassignment_and_three_attempt_limit(
    client: TestClient,
    container: AppContainer,
    clock,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    v1_headers = auth_header("vol-1", "Volunteer")
    v2_headers = auth_header("vol-2", "Volunteer")
    v3_headers = auth_header("vol-3", "Volunteer")
    v4_headers = auth_header("vol-4", "Volunteer")

    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")
    bootstrap_profile("vol-1", "Volunteer", "Vol One", "BHOPAL")
    bootstrap_profile("vol-2", "Volunteer", "Vol Two", "BHOPAL")
    bootstrap_profile("vol-3", "Volunteer", "Vol Three", "BHOPAL")
    bootstrap_profile("vol-4", "Volunteer", "Vol Four", "BHOPAL")

    inv = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 50},
    ).json()
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 15},
    ).json()
    alloc = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    attempt1 = alloc["assignment"]
    assert attempt1["attemptNumber"] == 1
    assert attempt1["volunteerId"] == "vol-1"

    # Attempt 1: Volunteer 1 declines -> automatically creates attempt 2 for vol-2, inventory unchanged
    dec1 = client.post(f"/deliveries/{attempt1['deliveryId']}/decline", headers=v1_headers)
    assert dec1.status_code == 200
    dec1_body = dec1.json()
    assert dec1_body["delivery"]["status"] == "DECLINED"
    assert dec1_body["attemptCount"] == 2
    assert dec1_body["dispatchStatus"] == "ASSIGNING"
    attempt2 = dec1_body["nextAssignment"]
    assert attempt2 is not None
    assert attempt2["volunteerId"] == "vol-2"
    assert client.get("/profiles/me", headers=v1_headers).json()["availability"] == "AVAILABLE"

    # Advance clock to exact expiry of attempt 2 (15 minutes)
    clock.advance(minutes=15)

    # Accept at expiresAt must fail with 409 ASSIGNMENT_EXPIRED even before expiry worker runs
    late_accept = client.post(f"/deliveries/{attempt2['deliveryId']}/accept", headers=v2_headers)
    assert late_accept.status_code == 409
    assert late_accept.json()["error"] == "ASSIGNMENT_EXPIRED"

    # Run expiry service -> expires attempt 2, unlocks vol-2, creates attempt 3 for vol-3
    summary1 = container.expiry.run_expiry_pass()
    assert summary1.expired_count == 1
    assert summary1.reassigned_count == 1
    assert client.get("/profiles/me", headers=v2_headers).json()["availability"] == "AVAILABLE"
    assert client.get(f"/deliveries/{attempt2['deliveryId']}", headers=v2_headers).json()["status"] == "EXPIRED"

    # Re-running expiry immediately does nothing (idempotent)
    summary_noop = container.expiry.run_expiry_pass()
    assert summary_noop.expired_count == 0
    assert summary_noop.reassigned_count == 0

    # Inventory reservation stays untouched across decline & expiry
    inv_mid = client.get(f"/inventory/{inv['inventoryId']}", headers=org_headers).json()
    assert inv_mid["availableQty"] == 35
    assert inv_mid["reservedQty"] == 15

    # Attempt 3 expires after another 15 minutes -> blocks at ATTEMPT_LIMIT even though vol-4 is free
    clock.advance(minutes=15)
    summary2 = container.expiry.run_expiry_pass()
    assert summary2.expired_count == 1
    assert summary2.blocked_count == 1

    req_blocked = client.get(f"/requests/{req['requestId']}", headers=org_headers).json()
    assert req_blocked["dispatchStatus"] == "NEEDS_COORDINATOR"
    assert req_blocked["assignmentBlockReason"] == "ATTEMPT_LIMIT"
    assert req_blocked["attemptCount"] == 3

    # 4th manual assignment must be rejected with 409 ATTEMPT_LIMIT
    fourth = client.post(
        f"/requests/{req['requestId']}/assignments",
        headers=org_headers,
        json={"volunteerId": "vol-4"},
    )
    assert fourth.status_code == 409
    assert fourth.json()["error"] == "ATTEMPT_LIMIT"

    # Audit trail preserves all 3 attempts in order
    attempts = client.get(f"/requests/{req['requestId']}/attempts", headers=org_headers).json()["items"]
    assert [a["attemptNumber"] for a in attempts] == [1, 2, 3]
    assert [a["status"] for a in attempts] == ["DECLINED", "EXPIRED", "EXPIRED"]

    # Volunteer 4 remained untouched
    assert client.get("/profiles/me", headers=v4_headers).json()["availability"] == "AVAILABLE"
    assert v3_headers is not None


def test_manual_coordinator_assignment_and_delivery_completion(
    client: TestClient,
    container: AppContainer,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    vol_headers = auth_header("vol-late", "Volunteer")
    bootstrap_profile("org-1", "Organisation", "Org One", "DELHI")
    bootstrap_profile("req-1", "Requester", "Req One", "DELHI")

    client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "DELHI", "itemType": "WARM_CLOTHING", "availableQty": 40},
    )
    inv_id = client.get("/organisations/me/inventory", headers=org_headers).json()["items"][0]["inventoryId"]

    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "DELHI", "itemType": "WARM_CLOTHING", "quantity": 12},
    ).json()

    # No volunteers in DELHI yet -> allocation succeeds, assignment blocks on NO_ELIGIBLE_VOLUNTEER
    alloc = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    assert alloc["assignment"] is None
    assert alloc["request"]["dispatchStatus"] == "NEEDS_COORDINATOR"
    assert alloc["request"]["assignmentBlockReason"] == "NO_ELIGIBLE_VOLUNTEER"

    # Dispatch listing filter works
    dispatch = client.get("/organisations/me/dispatch?dispatchStatus=NEEDS_COORDINATOR", headers=org_headers).json()
    assert len(dispatch["items"]) == 1

    # Register volunteer in wrong region -> manual assign returns 409 VOLUNTEER_UNAVAILABLE
    bootstrap_profile("vol-wrong", "Volunteer", "Wrong Region", "BHOPAL")
    bad_assign = client.post(
        f"/requests/{req['requestId']}/assignments",
        headers=org_headers,
        json={"volunteerId": "vol-wrong"},
    )
    assert bad_assign.status_code == 409
    assert bad_assign.json()["error"] == "VOLUNTEER_UNAVAILABLE"

    # Register eligible volunteer in DELHI and manually assign
    bootstrap_profile("vol-late", "Volunteer", "Late Volunteer", "DELHI")
    manual = client.post(
        f"/requests/{req['requestId']}/assignments",
        headers=org_headers,
        json={"volunteerId": "vol-late"},
    )
    assert manual.status_code == 200
    del_id = manual.json()["deliveryId"]
    assert manual.json()["attemptNumber"] == 1

    # Volunteer sees assignment, accepts (idempotent), starts transit, and delivers (idempotent)
    my_assignments = client.get("/volunteers/me/assignments", headers=vol_headers).json()["items"]
    assert len(my_assignments) == 1

    assert client.post(f"/deliveries/{del_id}/accept", headers=vol_headers).status_code == 200
    assert client.post(f"/deliveries/{del_id}/accept", headers=vol_headers).status_code == 200
    assert client.post(f"/deliveries/{del_id}/start", headers=vol_headers).status_code == 200

    done1 = client.post(f"/deliveries/{del_id}/deliver", headers=vol_headers)
    assert done1.status_code == 200
    assert done1.json()["delivery"]["status"] == "DELIVERED"
    assert done1.json()["requestStatus"] == "FULFILLED"
    assert done1.json()["dispatchStatus"] == "COMPLETED"

    # Duplicate deliver returns 200 and does NOT decrement reservedQty a second time
    done2 = client.post(f"/deliveries/{del_id}/deliver", headers=org_headers)
    assert done2.status_code == 200
    inv_final = client.get(f"/inventory/{inv_id}", headers=org_headers).json()
    assert inv_final["availableQty"] == 28
    assert inv_final["reservedQty"] == 0
    assert client.get("/profiles/me", headers=vol_headers).json()["availability"] == "AVAILABLE"

    # Verify notifications recorded without duplicates
    events = container.notifications.list_events()
    event_types = [e.event_type for e in events]
    assert "ALLOCATION_RESERVED" in event_types
    assert "COORDINATOR_INTERVENTION" in event_types
    assert "DELIVERY_COMPLETED" in event_types
    assert event_types.count("DELIVERY_COMPLETED") == 1


def test_expiry_recovery_resumes_assigning_without_active_delivery(
    client: TestClient,
    container: AppContainer,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")

    client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 20},
    )
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()

    # Simulate partial failure where allocation committed (ASSIGNING) and activeDeliveryId was not yet written
    stored_req = container.requests_repo.get_by_id(req["requestId"])
    assert stored_req is not None
    stored_req.status = "ALLOCATED"
    stored_req.dispatch_status = "ASSIGNING"
    stored_req.allocated_organisation_id = container.profiles_repo.get_by_user_id("org-1").organisation_id
    stored_req.allocated_quantity = 10
    stored_req.active_delivery_id = None
    container.requests_repo.save(stored_req)

    bootstrap_profile("vol-rec", "Volunteer", "Recovery Vol", "BHOPAL")
    summary = container.expiry.run_expiry_pass()
    assert summary.recovered_count == 1
    assert summary.reassigned_count == 1

    recovered = client.get(f"/requests/{req['requestId']}", headers=org_headers).json()
    assert recovered["attemptCount"] == 1
    assert recovered["activeDeliveryId"] is not None


def test_notification_failure_does_not_revert_committed_delivery(
    client: TestClient,
    container: AppContainer,
    bootstrap_profile,
    monkeypatch,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    vol_headers = auth_header("vol-1", "Volunteer")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")
    bootstrap_profile("vol-1", "Volunteer", "Rohan", "BHOPAL")

    inv = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 20},
    ).json()
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()
    alloc = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    del_id = alloc["assignment"]["deliveryId"]
    assert client.post(f"/deliveries/{del_id}/accept", headers=vol_headers).status_code == 200

    def boom(**_kwargs):
        raise RuntimeError("Simulated notification outage")

    monkeypatch.setattr(container.notifications, "notify", boom)

    done = client.post(f"/deliveries/{del_id}/deliver", headers=vol_headers)
    assert done.status_code == 200
    assert done.json()["requestStatus"] == "FULFILLED"

    inv_after = client.get(f"/inventory/{inv['inventoryId']}", headers=org_headers).json()
    assert inv_after["reservedQty"] == 0
    assert inv_after["availableQty"] == 10
