"""Tests for inventory management, request lifecycle, matching, and proposal rejection."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from src.common.errors import ForbiddenError, NotFoundError
from src.container import AppContainer
from src.models import Profile
from tests.conftest import auth_header, new_uuid


def test_inventory_create_list_get_patch_and_cross_org_isolation(client: TestClient) -> None:
    org1_headers = auth_header("org-1", "Organisation")
    org2_headers = auth_header("org-2", "Organisation")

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


def test_request_validation_and_idempotency(client: TestClient) -> None:
    req_headers = auth_header("req-1", "Requester")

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
) -> None:
    org1 = auth_header("org-1", "Organisation")
    org2 = auth_header("org-2", "Organisation")
    req_headers = auth_header("req-1", "Requester")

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


def test_request_pagination_visibility_and_cancellation(client: TestClient, clock) -> None:
    req1 = auth_header("req-1", "Requester")
    req2 = auth_header("req-2", "Requester")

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


def test_inventory_body_ignores_forged_fields_and_preserves_reserved_qty_on_patch(
    client: TestClient,
    container: AppContainer,
) -> None:
    org1_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")

    org1_profile = client.get("/profiles/me", headers=org1_headers).json()

    # Invalid create payloads -> 400 VALIDATION_ERROR
    for bad_body in [
        {"region": "BHOPAL\n", "itemType": "BLANKETS", "availableQty": 10},
        {"region": "A", "itemType": "BLANKETS", "availableQty": 10},
        {"region": "A" * 33, "itemType": "BLANKETS", "availableQty": 10},
        {"region": "BHOPAL", "itemType": "TENTS", "availableQty": 10},
        {"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": -1},
        {"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": True},
        {"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 10.5},
    ]:
        bad_res = client.post("/inventory", headers=org1_headers, json=bad_body)
        assert bad_res.status_code == 400
        assert bad_res.json()["error"] == "VALIDATION_ERROR"

    # Forged organisationId and reservedQty in body must be ignored
    created = client.post(
        "/inventory",
        headers=org1_headers,
        json={
            "region": "BHOPAL",
            "itemType": "BLANKETS",
            "availableQty": 50,
            "organisationId": "ORG_FORGED",
            "reservedQty": 25,
        },
    )
    assert created.status_code == 201
    inv = created.json()
    assert inv["organisationId"] == org1_profile["organisationId"]
    assert inv["reservedQty"] == 0
    for internal_key in ("regionItemPk", "regionItemSk", "orgInventoryPk", "orgInventorySk"):
        assert internal_key not in inv
    inv_id = inv["inventoryId"]

    # Create and allocate a request so reservedQty > 0
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 20},
    ).json()
    alloc = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org1_headers, "Idempotency-Key": new_uuid()},
    )
    assert alloc.status_code == 200

    # Ordinary stock adjustments (+ and -) must NEVER modify reservedQty or immutable fields
    up = client.patch(
        f"/inventory/{inv_id}",
        headers=org1_headers,
        json={
            "availableQtyDelta": 15,
            "reservedQty": 0,
            "region": "DELHI",
            "itemType": "FOOD_PACKS",
            "organisationId": "ORG_FORGED",
        },
    )
    assert up.status_code == 200
    assert up.json()["availableQty"] == 45
    assert up.json()["reservedQty"] == 20
    assert up.json()["region"] == "BHOPAL"
    assert up.json()["itemType"] == "BLANKETS"
    assert up.json()["organisationId"] == org1_profile["organisationId"]

    down = client.patch(f"/inventory/{inv_id}", headers=org1_headers, json={"availableQtyDelta": -5})
    assert down.status_code == 200
    assert down.json()["availableQty"] == 40
    assert down.json()["reservedQty"] == 20

    # Out-of-bounds, bool, float, or excessive negative deltas must fail without changing quantities
    for bad_delta in [-1001, 1001, False, 5.5, -41]:
        bad_patch = client.patch(
            f"/inventory/{inv_id}",
            headers=org1_headers,
            json={"availableQtyDelta": bad_delta},
        )
        assert bad_patch.status_code == 400
        assert bad_patch.json()["error"] == "VALIDATION_ERROR"

    after = client.get(f"/inventory/{inv_id}", headers=org1_headers).json()
    assert after["availableQty"] == 40
    assert after["reservedQty"] == 20

    # Missing organisationId on an ORGANISATION profile must be rejected
    orphan_caller = Profile(user_id="org-orphan", role="ORGANISATION", display_name="Orphan", organisation_id=None)
    with pytest.raises(ForbiddenError):
        container.inventory.create_inventory(
            orphan_caller, region="BHOPAL", item_type="BLANKETS", available_qty=5
        )
    with pytest.raises(ForbiddenError):
        container.inventory.list_organisation_inventory(orphan_caller)
    with pytest.raises(NotFoundError):
        container.inventory.get_inventory(orphan_caller, inv_id)


def test_matching_selects_highest_sufficient_quantity_and_enforces_rejection_cap(
    client: TestClient,
    container: AppContainer,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")

    # Insufficient matching row, lower sufficient row, highest sufficient row, wrong itemType, wrong region
    client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 10},
    )
    client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 30},
    )
    best = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 60},
    ).json()
    client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "WARM_CLOTHING", "availableQty": 100},
    )
    client.post(
        "/inventory",
        headers=org_headers,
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
    assert req["proposedInventoryId"] == best["inventoryId"]

    stored_best = container.inventory_repo.get_by_id(best["inventoryId"])
    assert stored_best is not None
    assert stored_best.available_qty == 60
    assert stored_best.reserved_qty == 0

    # Verify max 10 rejected inventory IDs limit -> 409 CONFLICT
    stored_req = container.requests_repo.get_by_id(req["requestId"])
    assert stored_req is not None
    stored_req.rejected_inventory_ids = [f"inv-{i}" for i in range(10)]
    container.requests_repo.save(stored_req)

    cap_res = client.post(f"/requests/{req['requestId']}/proposal/reject", headers=org_headers)
    assert cap_res.status_code == 409
    assert cap_res.json()["error"] == "CONFLICT"


def test_request_edge_validation_concurrent_idempotency_and_response_contract(
    client: TestClient,
    container: AppContainer,
) -> None:
    req1_headers = auth_header("req-1", "Requester")
    req2_headers = auth_header("req-2", "Requester")

    # Invalid Idempotency-Key UUID
    bad_key = client.post(
        "/requests",
        headers={**req1_headers, "Idempotency-Key": "not-a-uuid"},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 5},
    )
    assert bad_key.status_code == 400
    assert bad_key.json()["error"] == "VALIDATION_ERROR"

    # Additional edge validation checks (newline in region, length, hyphen, negative/false/float qty)
    for bad_body in [
        {"region": "BHOPAL\n", "itemType": "BLANKETS", "quantity": 5},
        {"region": "A", "itemType": "BLANKETS", "quantity": 5},
        {"region": "A" * 33, "itemType": "BLANKETS", "quantity": 5},
        {"region": "BHOPAL-1", "itemType": "BLANKETS", "quantity": 5},
        {"region": "BHOPAL", "itemType": "BLANKETS", "quantity": -5},
        {"region": "BHOPAL", "itemType": "BLANKETS", "quantity": False},
        {"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 5.5},
    ]:
        res = client.post(
            "/requests",
            headers={**req1_headers, "Idempotency-Key": new_uuid()},
            json=bad_body,
        )
        assert res.status_code == 400
        assert res.json()["error"] == "VALIDATION_ERROR"

    # Concurrent duplicate Idempotency-Key calls yield exactly one 201 and remaining 200
    shared_key = new_uuid()
    payload = {"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10}

    def submit(_: int) -> tuple[int, dict]:
        r = client.post("/requests", headers={**req1_headers, "Idempotency-Key": shared_key}, json=payload)
        return r.status_code, r.json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(submit, range(4)))

    statuses = sorted(code for code, _ in results)
    assert statuses == [200, 200, 200, 201]
    assert {body["requestId"] for _, body in results} == {shared_key}
    assert len(container.store.requests) == 1

    # Response omits internal index / idempotency / notification attributes
    sample = results[0][1]
    for internal_key in (
        "requesterPk",
        "requesterSk",
        "proposalPk",
        "proposalSk",
        "allocatedOrgPk",
        "allocatedOrgSk",
        "dispatchPk",
        "dispatchSk",
        "allocationIdempotencyKey",
        "lastNotifiedEventKey",
    ):
        assert internal_key not in sample

    # Different requester reusing the same Idempotency-Key -> 409 CONFLICT
    hijack = client.post(
        "/requests",
        headers={**req2_headers, "Idempotency-Key": shared_key},
        json=payload,
    )
    assert hijack.status_code == 409
    assert hijack.json()["error"] == "CONFLICT"


def test_inventory_pagination_and_invalid_pagination_params(client: TestClient) -> None:
    org1 = auth_header("org-1", "Organisation")
    org2 = auth_header("org-2", "Organisation")
    req1 = auth_header("req-1", "Requester")

    for qty in (10, 20, 30):
        r = client.post(
            "/inventory",
            headers=org1,
            json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": qty},
        )
        assert r.status_code == 201
    # Org 2 item must never appear in Org 1 listing
    client.post(
        "/inventory",
        headers=org2,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 99},
    )

    page1 = client.get("/organisations/me/inventory?limit=2", headers=org1).json()
    assert len(page1["items"]) == 2
    assert page1["nextToken"] is not None

    page2 = client.get(
        f"/organisations/me/inventory?limit=2&nextToken={page1['nextToken']}",
        headers=org1,
    ).json()
    assert len(page2["items"]) == 1
    assert page2["nextToken"] is None

    all_ids = {i["inventoryId"] for i in page1["items"] + page2["items"]}
    assert len(all_ids) == 3

    # Invalid limit and nextToken rejected with 400 VALIDATION_ERROR on both list routes
    for path, headers in [("/requests/mine", req1), ("/organisations/me/inventory", org1)]:
        for bad_query in ["limit=0", "limit=51", "limit=-1", "limit=abc", "limit=true", "limit=false", "nextToken=!!!"]:
            bad_res = client.get(f"{path}?{bad_query}", headers=headers)
            assert bad_res.status_code == 400
            assert bad_res.json()["error"] == "VALIDATION_ERROR"


def test_request_visibility_rules_cancellation_guards_and_unauthenticated_access(
    client: TestClient,
    container: AppContainer,
    bootstrap_profile,
) -> None:
    req1 = auth_header("req-1", "Requester")
    req2 = auth_header("req-2", "Requester")
    org1 = auth_header("org-1", "Organisation")
    org2 = auth_header("org-2", "Organisation")
    vol1 = auth_header("vol-1", "Volunteer")
    vol2 = auth_header("vol-2", "Volunteer")
    bootstrap_profile("vol-1", "Volunteer", "Vol One", "BHOPAL")
    bootstrap_profile("vol-2", "Volunteer", "Vol Two", "BHOPAL")

    # Missing Authorization header on Phase 3 endpoints -> 401
    for method, path in [
        ("POST", "/requests"),
        ("GET", "/requests/mine"),
        ("GET", "/requests/some-id"),
        ("POST", "/requests/some-id/cancel"),
        ("POST", "/requests/some-id/match"),
        ("POST", "/requests/some-id/proposal/reject"),
        ("POST", "/inventory"),
        ("GET", "/organisations/me/inventory"),
        ("GET", "/inventory/some-id"),
        ("PATCH", "/inventory/some-id"),
    ]:
        res = client.request(method, path, json={} if method in {"POST", "PATCH"} else None)
        assert res.status_code == 401
        assert res.json()["error"] == "UNAUTHENTICATED"

    client.post(
        "/inventory",
        headers=org1,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 50},
    )

    # Unmatched request cannot be viewed by an ORGANISATION profile with organisation_id=None
    unmatched = client.post(
        "/requests",
        headers={**req1, "Idempotency-Key": new_uuid()},
        json={"region": "JAIPUR", "itemType": "BLANKETS", "quantity": 5},
    ).json()
    orphan_org = Profile(user_id="org-none", role="ORGANISATION", display_name="NoOrg", organisation_id=None)
    with pytest.raises(NotFoundError):
        container.requests.get_request_for_caller(orphan_org, unmatched["requestId"])

    # Matched request visibility: owner, proposed org -> 200; unrelated org, unassigned volunteer -> 404
    req = client.post(
        "/requests",
        headers={**req1, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()
    assert client.get(f"/requests/{req['requestId']}", headers=req1).status_code == 200
    assert client.get(f"/requests/{req['requestId']}", headers=org1).status_code == 200
    assert client.get(f"/requests/{req['requestId']}", headers=org2).status_code == 404
    assert client.get(f"/requests/{req['requestId']}", headers=vol1).status_code == 404

    # Another requester cannot cancel -> 404
    assert client.post(f"/requests/{req['requestId']}/cancel", headers=req2).status_code == 404

    # Cancel removes request from proposed org's proposal queue
    assert len(client.get("/organisations/me/proposals", headers=org1).json()["items"]) == 1
    assert client.post(f"/requests/{req['requestId']}/cancel", headers=req1).status_code == 200
    assert len(client.get("/organisations/me/proposals", headers=org1).json()["items"]) == 0

    # Allocate a second request -> assigned volunteer can view, other volunteer gets 404, requester cannot cancel
    req_alloc = client.post(
        "/requests",
        headers={**req1, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()
    alloc_res = client.post(
        f"/requests/{req_alloc['requestId']}/allocation",
        headers={**org1, "Idempotency-Key": new_uuid()},
    )
    assert alloc_res.status_code == 200
    assigned_vol_id = alloc_res.json()["assignment"]["volunteerId"]
    assigned_headers = vol1 if assigned_vol_id == "vol-1" else vol2
    other_headers = vol2 if assigned_vol_id == "vol-1" else vol1

    assert client.get(f"/requests/{req_alloc['requestId']}", headers=assigned_headers).status_code == 200
    assert client.get(f"/requests/{req_alloc['requestId']}", headers=other_headers).status_code == 404

    cancel_allocated = client.post(f"/requests/{req_alloc['requestId']}/cancel", headers=req1)
    assert cancel_allocated.status_code == 409
    assert cancel_allocated.json()["error"] == "ILLEGAL_TRANSITION"


def test_transaction_manager_rollback_on_failure(client: TestClient, container: AppContainer) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")

    inv = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 50},
    ).json()
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()

    inv_id = inv["inventoryId"]
    req_id = req["requestId"]

    with pytest.raises(RuntimeError, match="boom"):
        with container.tx.atomic():
            stored_inv = container.inventory_repo.get_by_id(inv_id)
            assert stored_inv is not None
            stored_inv.available_qty = 0
            stored_inv.reserved_qty = 50
            container.inventory_repo.save(stored_inv)

            with container.tx.atomic():
                stored_req = container.requests_repo.get_by_id(req_id)
                assert stored_req is not None
                stored_req.status = "ALLOCATED"
                container.requests_repo.save(stored_req)
                raise RuntimeError("boom")

    inv_after = container.inventory_repo.get_by_id(inv_id)
    req_after = container.requests_repo.get_by_id(req_id)
    assert inv_after is not None and inv_after.available_qty == 50 and inv_after.reserved_qty == 0
    assert req_after is not None and req_after.status == "OPEN"
