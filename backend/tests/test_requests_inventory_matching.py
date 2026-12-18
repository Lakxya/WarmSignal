"""Tests for inventory management, request lifecycle, matching, and proposal rejection."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_header, new_uuid


def test_inventory_create_list_get_patch_and_cross_org_isolation(
    client: TestClient,
    bootstrap_profile,
) -> None:
    org1_headers = auth_header("org-1", "Organisation")
    org2_headers = auth_header("org-2", "Organisation")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("org-2", "Organisation", "Org Two", "BHOPAL")

    create_res = client.post(
        "/inventory",
        headers=org1_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 50},
    )
    assert create_res.status_code == 201
    inv = create_res.json()
    assert inv["availableQty"] == 50
    assert inv["reservedQty"] == 0
    inv_id = inv["inventoryId"]

    # List my inventory
    list_res = client.get("/organisations/me/inventory", headers=org1_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()["items"]) == 1

    # Org 2 cannot read or patch Org 1's inventory -> 404
    assert client.get(f"/inventory/{inv_id}", headers=org2_headers).status_code == 404
    assert (
        client.patch(
            f"/inventory/{inv_id}",
            headers=org2_headers,
            json={"availableQtyDelta": 5},
        ).status_code
        == 404
    )

    # Requester also gets 404 on GET /inventory/{id}
    assert client.get(f"/inventory/{inv_id}", headers=auth_header("req-1", "Requester")).status_code == 404

    # Positive & negative adjustments
    patch_ok = client.patch(f"/inventory/{inv_id}", headers=org1_headers, json={"availableQtyDelta": -20})
    assert patch_ok.status_code == 200
    assert patch_ok.json()["availableQty"] == 30
    assert patch_ok.json()["reservedQty"] == 0

    # Prevent negative stock -> 400 VALIDATION_ERROR
    patch_neg = client.patch(f"/inventory/{inv_id}", headers=org1_headers, json={"availableQtyDelta": -31})
    assert patch_neg.status_code == 400
    assert patch_neg.json()["error"] == "VALIDATION_ERROR"

    # Zero delta or boolean rejected
    assert client.patch(f"/inventory/{inv_id}", headers=org1_headers, json={"availableQtyDelta": 0}).status_code == 400
    assert client.patch(f"/inventory/{inv_id}", headers=org1_headers, json={"availableQtyDelta": True}).status_code == 400


def test_request_validation_and_idempotency(
    client: TestClient,
    bootstrap_profile,
) -> None:
    req_headers = auth_header("req-1", "Requester")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")

    # Missing Idempotency-Key -> 400
    no_key = client.post(
        "/requests",
        headers=req_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    )
    assert no_key.status_code == 400
    assert no_key.json()["error"] == "VALIDATION_ERROR"

    # Invalid quantity / region / itemType -> 400
    for bad_body in [
        {"region": "bhopal", "itemType": "BLANKETS", "quantity": 10},
        {"region": "BHOPAL", "itemType": "HEATERS", "quantity": 10},
        {"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 0},
        {"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 101},
        {"region": "BHOPAL", "itemType": "BLANKETS", "quantity": True},
    ]:
        bad = client.post(
            "/requests",
            headers={**req_headers, "Idempotency-Key": new_uuid()},
            json=bad_body,
        )
        assert bad.status_code == 400
        assert bad.json()["error"] == "VALIDATION_ERROR"

    key = new_uuid()
    first = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": key},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    )
    assert first.status_code == 201
    assert first.json()["requestId"] == key
    assert first.json()["matchStatus"] == "UNMATCHED"

    # Replay same key & body -> 200
    replay = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": key},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    )
    assert replay.status_code == 200
    assert replay.json()["requestId"] == key

    # Same key with different payload -> 409 CONFLICT
    mismatch = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": key},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 15},
    )
    assert mismatch.status_code == 409
    assert mismatch.json()["error"] == "CONFLICT"


def test_matching_tiebreak_does_not_reserve_and_reject_rematch_flow(
    client: TestClient,
    container,
    bootstrap_profile,
) -> None:
    org1 = auth_header("org-1", "Organisation")
    org2 = auth_header("org-2", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("org-2", "Organisation", "Org Two", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")

    # Create two inventories in BHOPAL with equal quantity to verify inventoryId tie-break
    inv_a = client.post(
        "/inventory",
        headers=org1,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 40},
    ).json()
    inv_b = client.post(
        "/inventory",
        headers=org2,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 40},
    ).json()
    smaller_inv, larger_inv = sorted([inv_a, inv_b], key=lambda x: x["inventoryId"])
    smaller_org = org1 if smaller_inv["organisationId"] == inv_a["organisationId"] else org2
    larger_org = org2 if smaller_org == org1 else org1

    # Also add a larger quantity in a different region/itemType that must be ignored
    client.post(
        "/inventory",
        headers=org1,
        json={"region": "JAIPUR", "itemType": "BLANKETS", "availableQty": 100},
    )

    req_res = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 25},
    )
    assert req_res.status_code == 201
    req = req_res.json()
    assert req["matchStatus"] == "PENDING"
    assert req["proposedInventoryId"] == smaller_inv["inventoryId"]
    assert req["proposedOrganisationId"] == smaller_inv["organisationId"]

    # Matching MUST NOT reserve or modify inventory
    stored_smaller = container.inventory_repo.get_by_id(smaller_inv["inventoryId"])
    assert stored_smaller is not None
    assert stored_smaller.available_qty == 40
    assert stored_smaller.reserved_qty == 0

    # Non-proposed org cannot reject proposal -> 404
    assert client.post(f"/requests/{req['requestId']}/proposal/reject", headers=larger_org).status_code == 404

    # Non-coordinator member gets 403
    org1_profile = container.profiles_repo.get_by_user_id("org-1")
    org2_profile = container.profiles_repo.get_by_user_id("org-2")
    target_user = org1_profile if smaller_org == org1 else org2_profile
    assert target_user is not None
    target_user.membership_role = "member"
    container.profiles_repo.save(target_user)
    member_reject = client.post(f"/requests/{req['requestId']}/proposal/reject", headers=smaller_org)
    assert member_reject.status_code == 403
    assert member_reject.json()["error"] == "FORBIDDEN"

    # Restore coordinator and reject proposal -> switches to other candidate
    target_user.membership_role = "coordinator"
    container.profiles_repo.save(target_user)
    rej1 = client.post(f"/requests/{req['requestId']}/proposal/reject", headers=smaller_org)
    assert rej1.status_code == 200
    assert rej1.json()["proposedInventoryId"] == larger_inv["inventoryId"]
    assert rej1.json()["rejectedInventoryIds"] == [smaller_inv["inventoryId"]]

    # Reject second candidate -> UNMATCHED
    rej2 = client.post(f"/requests/{req['requestId']}/proposal/reject", headers=larger_org)
    assert rej2.status_code == 200
    assert rej2.json()["matchStatus"] == "UNMATCHED"
    assert rej2.json()["proposedInventoryId"] is None

    # Add a third matching inventory and rematch as requester
    inv_c = client.post(
        "/inventory",
        headers=org1,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 30},
    ).json()
    rematch = client.post(f"/requests/{req['requestId']}/match", headers=req_headers)
    assert rematch.status_code == 200
    assert rematch.json()["matchStatus"] == "PENDING"
    assert rematch.json()["proposedInventoryId"] == inv_c["inventoryId"]


def test_request_pagination_visibility_and_cancellation(
    client: TestClient,
    clock,
    bootstrap_profile,
) -> None:
    req1 = auth_header("req-1", "Requester")
    req2 = auth_header("req-2", "Requester")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")
    bootstrap_profile("req-2", "Requester", "Req Two", "BHOPAL")

    created_ids = []
    for _ in range(3):
        clock.advance(seconds=5)
        r = client.post(
            "/requests",
            headers={**req1, "Idempotency-Key": new_uuid()},
            json={"region": "BHOPAL", "itemType": "FOOD_PACKS", "quantity": 5},
        )
        assert r.status_code == 201
        created_ids.append(r.json()["requestId"])

    page1 = client.get("/requests/mine?limit=2", headers=req1).json()
    assert len(page1["items"]) == 2
    assert page1["nextToken"] is not None
    # Newest first
    assert page1["items"][0]["requestId"] == created_ids[2]

    page2 = client.get(f"/requests/mine?limit=2&nextToken={page1['nextToken']}", headers=req1).json()
    assert len(page2["items"]) == 1
    assert page2["nextToken"] is None
    assert page2["items"][0]["requestId"] == created_ids[0]

    # Another requester gets 404
    assert client.get(f"/requests/{created_ids[0]}", headers=req2).status_code == 404

    # Cancel OPEN request
    cancel_res = client.post(f"/requests/{created_ids[0]}/cancel", headers=req1)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"
    assert cancel_res.json()["dispatchStatus"] == "CANCELLED"

    # Cancelling again returns 409 ILLEGAL_TRANSITION
    cancel_again = client.post(f"/requests/{created_ids[0]}/cancel", headers=req1)
    assert cancel_again.status_code == 409
    assert cancel_again.json()["error"] == "ILLEGAL_TRANSITION"
