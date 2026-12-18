"""Tests for atomic allocation, idempotency, insufficient stock, concurrency, and release."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from src.container import AppContainer
from tests.conftest import auth_header, new_uuid


def test_allocation_reserves_atomically_and_replays_idempotently(
    client: TestClient,
    container: AppContainer,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")
    bootstrap_profile("vol-1", "Volunteer", "Rohan", "BHOPAL")

    inv = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 50},
    ).json()
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 20},
    ).json()

    # Check proposal queue
    proposals = client.get("/organisations/me/proposals", headers=org_headers).json()
    assert len(proposals["items"]) == 1

    alloc_key = new_uuid()
    alloc_res = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": alloc_key},
    )
    assert alloc_res.status_code == 200
    body = alloc_res.json()
    assert body["request"]["status"] == "ALLOCATED"
    assert body["request"]["dispatchStatus"] == "ASSIGNING"
    assert body["request"]["allocatedQuantity"] == 20
    assert body["assignment"] is not None
    assert body["assignment"]["attemptNumber"] == 1
    assert body["assignment"]["status"] == "PENDING_ACCEPTANCE"

    inv_after = container.inventory_repo.get_by_id(inv["inventoryId"])
    assert inv_after is not None
    assert inv_after.available_qty == 30
    assert inv_after.reserved_qty == 20

    # Idempotent replay with same key returns same state and does NOT double reserve or create attempt 2
    replay = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": alloc_key},
    )
    assert replay.status_code == 200
    assert replay.json()["assignment"]["deliveryId"] == body["assignment"]["deliveryId"]
    inv_replay = container.inventory_repo.get_by_id(inv["inventoryId"])
    assert inv_replay is not None
    assert inv_replay.available_qty == 30
    assert inv_replay.reserved_qty == 20

    # Different key after allocation returns 409 CONFLICT
    diff_key = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    )
    assert diff_key.status_code == 409
    assert diff_key.json()["error"] == "CONFLICT"


def test_allocation_insufficient_stock_and_proposal_mismatch(
    client: TestClient,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")

    inv = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 25},
    ).json()
    req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 20},
    ).json()

    # Shrink available stock below request quantity before coordinator approves
    client.patch(
        f"/inventory/{inv['inventoryId']}",
        headers=org_headers,
        json={"availableQtyDelta": -10},
    )

    fail_res = client.post(
        f"/requests/{req['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    )
    assert fail_res.status_code == 409
    assert fail_res.json()["error"] == "INSUFFICIENT_STOCK"

    # Inventory & request remain unchanged
    inv_check = client.get(f"/inventory/{inv['inventoryId']}", headers=org_headers).json()
    assert inv_check["availableQty"] == 15
    assert inv_check["reservedQty"] == 0
    req_check = client.get(f"/requests/{req['requestId']}", headers=req_headers).json()
    assert req_check["status"] == "OPEN"


def test_concurrent_allocations_against_limited_stock(
    client: TestClient,
    bootstrap_profile,
) -> None:
    org_headers = auth_header("org-1", "Organisation")
    req_headers = auth_header("req-1", "Requester")
    bootstrap_profile("org-1", "Organisation", "Org One", "BHOPAL")
    bootstrap_profile("req-1", "Requester", "Req One", "BHOPAL")

    inv = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 25},
    ).json()
    req1 = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 20},
    ).json()
    req2 = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 20},
    ).json()

    def approve(rid: str) -> int:
        r = client.post(
            f"/requests/{rid}/allocation",
            headers={**org_headers, "Idempotency-Key": new_uuid()},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(approve, [req1["requestId"], req2["requestId"]]))

    assert sorted(statuses) == [200, 409]
    inv_after = client.get(f"/inventory/{inv['inventoryId']}", headers=org_headers).json()
    assert inv_after["availableQty"] == 5
    assert inv_after["reservedQty"] == 20


def test_allocation_release_before_and_after_acceptance(
    client: TestClient,
    bootstrap_profile,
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
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 30},
    ).json()

    # Case 1: Release while offer is PENDING_ACCEPTANCE
    req1 = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()
    alloc1 = client.post(
        f"/requests/{req1['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    del1_id = alloc1["assignment"]["deliveryId"]

    rel1 = client.post(f"/requests/{req1['requestId']}/allocation/release", headers=org_headers)
    assert rel1.status_code == 200
    assert rel1.json()["status"] == "CANCELLED"
    assert rel1.json()["dispatchStatus"] == "CANCELLED"

    # Stock returned and volunteer unlocked
    inv_check = client.get(f"/inventory/{inv['inventoryId']}", headers=org_headers).json()
    assert inv_check["availableQty"] == 30
    assert inv_check["reservedQty"] == 0
    assert client.get(f"/deliveries/{del1_id}", headers=vol_headers).json()["status"] == "CANCELLED"
    assert client.get("/profiles/me", headers=vol_headers).json()["availability"] == "AVAILABLE"

    # Case 2: Release blocked once volunteer accepts
    req2 = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    ).json()
    alloc2 = client.post(
        f"/requests/{req2['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    del2_id = alloc2["assignment"]["deliveryId"]
    assert client.post(f"/deliveries/{del2_id}/accept", headers=vol_headers).status_code == 200

    blocked_rel = client.post(f"/requests/{req2['requestId']}/allocation/release", headers=org_headers)
    assert blocked_rel.status_code == 409
    assert blocked_rel.json()["error"] == "ILLEGAL_TRANSITION"
