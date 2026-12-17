"""Tests for local authentication, profile bootstrap, and role/ownership permissions."""

from __future__ import annotations

import base64
import json

from fastapi.testclient import TestClient

from src.container import AppContainer
from tests.conftest import auth_header, new_uuid


def test_missing_and_malformed_tokens_return_401(client: TestClient) -> None:
    for headers in [
        {},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer not-a-valid-token"},
        {"Authorization": "Bearer dev:req-1:Requester:expired"},
    ]:
        res = client.get("/profiles/me", headers=headers)
        assert res.status_code == 401
        assert res.json()["error"] == "UNAUTHENTICATED"


def test_expired_json_token_returns_401(client: TestClient, clock) -> None:
    past_exp = int(clock().timestamp()) - 10
    claims = json.dumps({"sub": "req-exp", "cognito:groups": ["Requester"], "exp": past_exp})
    b64 = base64.urlsafe_b64encode(claims.encode("utf-8")).decode("ascii").rstrip("=")
    res = client.get("/profiles/me", headers={"Authorization": f"Bearer {b64}"})
    assert res.status_code == 401
    assert res.json()["error"] == "UNAUTHENTICATED"


def test_multiple_or_unknown_groups_return_403(client: TestClient) -> None:
    res_multi = client.get("/profiles/me", headers={"Authorization": "Bearer dev:u1:Requester,Volunteer"})
    assert res_multi.status_code == 403
    assert res_multi.json()["error"] == "FORBIDDEN"

    res_unknown = client.get("/profiles/me", headers={"Authorization": "Bearer dev:u2:Admin"})
    assert res_unknown.status_code == 403
    assert res_unknown.json()["error"] == "FORBIDDEN"


def test_profile_bootstrap_and_tampered_role_rejection(client: TestClient) -> None:
    org = client.get("/profiles/me", headers=auth_header("org-1", "Organisation")).json()
    assert org["userId"] == "org-1"
    assert org["role"] == "ORGANISATION"
    assert org["membershipRole"] == "coordinator"
    assert org["organisationId"].startswith("ORG_")
    assert org["availability"] is None

    req = client.get("/profiles/me", headers=auth_header("req-1", "Requester")).json()
    assert req["role"] == "REQUESTER"
    assert req["organisationId"] is None
    assert req["membershipRole"] is None

    vol = client.get("/profiles/me", headers=auth_header("vol-1", "Volunteer")).json()
    assert vol["role"] == "VOLUNTEER"
    assert vol["availability"] == "AVAILABLE"
    assert vol["organisationId"] is None

    # Tampered token claiming Volunteer for an existing Requester user must be rejected
    tampered = client.get("/profiles/me", headers=auth_header("req-1", "Volunteer"))
    assert tampered.status_code == 403
    assert tampered.json()["error"] == "FORBIDDEN"


def test_profile_update_ignores_forged_role_and_protects_locked_volunteer(
    client: TestClient,
    container: AppContainer,
    bootstrap_profile,
) -> None:
    req_profile = bootstrap_profile("req-1", "Requester", "Asha Shelter", "BHOPAL")
    assert req_profile["displayName"] == "Asha Shelter"

    # Attempt to forge role / membershipRole / organisationId via PUT body
    res = client.put(
        "/profiles/me",
        headers=auth_header("req-1", "Requester"),
        json={
            "displayName": "Updated Shelter",
            "region": "DELHI",
            "role": "ORGANISATION",
            "membershipRole": "coordinator",
            "organisationId": "ORG_FORGED",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["role"] == "REQUESTER"
    assert body["membershipRole"] is None
    assert body["organisationId"] is None
    assert body["displayName"] == "Updated Shelter"
    assert body["region"] == "DELHI"

    # Non-volunteer cannot set availability
    non_vol = client.put(
        "/profiles/me",
        headers=auth_header("req-1", "Requester"),
        json={"availability": "AVAILABLE"},
    )
    assert non_vol.status_code == 400
    assert non_vol.json()["error"] == "VALIDATION_ERROR"

    # Volunteer can toggle AVAILABLE <-> UNAVAILABLE when unlocked
    vol = bootstrap_profile("vol-1", "Volunteer", "Rohan", "BHOPAL")
    assert vol["availability"] == "AVAILABLE"
    toggled = client.put(
        "/profiles/me",
        headers=auth_header("vol-1", "Volunteer"),
        json={"availability": "UNAVAILABLE"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["availability"] == "UNAVAILABLE"

    # Lock volunteer with active assignment and verify availability change returns 409 ILLEGAL_TRANSITION
    stored_vol = container.profiles_repo.get_by_user_id("vol-1")
    assert stored_vol is not None
    stored_vol.availability = "OFFERED"
    stored_vol.current_assignment_id = new_uuid()
    container.profiles_repo.save(stored_vol)

    locked_res = client.put(
        "/profiles/me",
        headers=auth_header("vol-1", "Volunteer"),
        json={"availability": "AVAILABLE"},
    )
    assert locked_res.status_code == 409
    assert locked_res.json()["error"] == "ILLEGAL_TRANSITION"


def test_role_based_route_permissions(client: TestClient) -> None:
    res = client.post(
        "/requests",
        headers={**auth_header("org-1", "Organisation"), "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    )
    assert res.status_code == 403
    assert res.json()["error"] == "FORBIDDEN"

    res_inv = client.post(
        "/inventory",
        headers=auth_header("req-1", "Requester"),
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 10},
    )
    assert res_inv.status_code == 403
    assert res_inv.json()["error"] == "FORBIDDEN"
