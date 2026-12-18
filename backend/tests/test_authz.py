"""Tests for local authentication, profile bootstrap, and role/ownership permissions."""

from __future__ import annotations

import base64
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from src.common.auth import extract_identity_from_authorizer_context, verify_profile_matches_identity
from src.common.errors import ForbiddenError, UnauthenticatedError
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

    res_vol_req = client.post(
        "/requests",
        headers={**auth_header("vol-1", "Volunteer"), "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 10},
    )
    assert res_vol_req.status_code == 403
    assert res_vol_req.json()["error"] == "FORBIDDEN"

    res_vol_inv = client.get("/organisations/me/inventory", headers=auth_header("vol-1", "Volunteer"))
    assert res_vol_inv.status_code == 403
    assert res_vol_inv.json()["error"] == "FORBIDDEN"

    res_req_inv = client.get("/organisations/me/inventory", headers=auth_header("req-1", "Requester"))
    assert res_req_inv.status_code == 403
    assert res_req_inv.json()["error"] == "FORBIDDEN"

    res_org_mine = client.get("/requests/mine", headers=auth_header("org-1", "Organisation"))
    assert res_org_mine.status_code == 403
    assert res_org_mine.json()["error"] == "FORBIDDEN"

    res_org_vol = client.get("/volunteers/me/assignments", headers=auth_header("org-1", "Organisation"))
    assert res_org_vol.status_code == 403
    assert res_org_vol.json()["error"] == "FORBIDDEN"


def test_unverified_jwt_and_missing_group_claims_rejected(client: TestClient) -> None:
    header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').decode("ascii").rstrip("=")
    payload = (
        base64.urlsafe_b64encode(json.dumps({"sub": "attacker", "cognito:groups": ["Organisation"]}).encode("utf-8"))
        .decode("ascii")
        .rstrip("=")
    )
    fake_jwt = f"{header}.{payload}.fake-sig"
    jwt_res = client.get("/profiles/me", headers={"Authorization": f"Bearer {fake_jwt}"})
    assert jwt_res.status_code == 401
    assert jwt_res.json()["error"] == "UNAUTHENTICATED"

    no_group_claims = base64.urlsafe_b64encode(json.dumps({"sub": "no-group-user"}).encode("utf-8")).decode("ascii").rstrip("=")
    missing_group_res = client.get("/profiles/me", headers={"Authorization": f"Bearer {no_group_claims}"})
    assert missing_group_res.status_code == 403
    assert missing_group_res.json()["error"] == "FORBIDDEN"

    bad_entry_claims = (
        base64.urlsafe_b64encode(json.dumps({"sub": "bad-group-user", "cognito:groups": ["Requester", 123]}).encode("utf-8"))
        .decode("ascii")
        .rstrip("=")
    )
    bad_entry_res = client.get("/profiles/me", headers={"Authorization": f"Bearer {bad_entry_claims}"})
    assert bad_entry_res.status_code == 403
    assert bad_entry_res.json()["error"] == "FORBIDDEN"


def test_repeated_and_concurrent_bootstrap_does_not_duplicate_or_mutate(
    client: TestClient,
    container: AppContainer,
) -> None:
    org_headers = auth_header("org-dup", "Organisation")
    first_org = client.get("/profiles/me", headers=org_headers).json()
    second_org = client.get("/profiles/me", headers=org_headers).json()
    assert first_org == second_org
    assert first_org["role"] == "ORGANISATION"
    assert first_org["membershipRole"] == "coordinator"
    assert first_org["organisationId"].startswith("ORG_")

    stored_first = container.profiles_repo.get_by_user_id("org-dup")
    assert stored_first is not None

    # Concurrent bootstrap calls against the same user id must yield a single profile and same organisationId
    def bootstrap_org(_: int) -> dict:
        r = client.get("/profiles/me", headers=auth_header("org-concurrent", "Organisation"))
        assert r.status_code == 200
        return r.json()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(bootstrap_org, range(5)))

    org_ids = {r["organisationId"] for r in results}
    assert len(org_ids) == 1
    assert {r["membershipRole"] for r in results} == {"coordinator"}
    assert len([p for p in container.store.profiles.values() if p.user_id == "org-concurrent"]) == 1

    # Repeated bootstrap for Requester and Volunteer must keep organisationId None and avoid duplicates
    req1 = client.get("/profiles/me", headers=auth_header("req-dup", "Requester")).json()
    req2 = client.get("/profiles/me", headers=auth_header("req-dup", "Requester")).json()
    assert req1 == req2
    assert req1["organisationId"] is None
    assert req1["membershipRole"] is None

    vol1 = client.get("/profiles/me", headers=auth_header("vol-dup", "Volunteer")).json()
    vol2 = client.get("/profiles/me", headers=auth_header("vol-dup", "Volunteer")).json()
    assert vol1 == vol2
    assert vol1["organisationId"] is None
    assert vol1["availability"] == "AVAILABLE"


def test_user_cannot_access_or_update_another_users_profile(client: TestClient) -> None:
    org_a = client.get("/profiles/me", headers=auth_header("org-a", "Organisation")).json()
    req_b = client.get("/profiles/me", headers=auth_header("req-b", "Requester")).json()
    assert org_a["userId"] == "org-a"
    assert req_b["userId"] == "req-b"

    # Passing another user's id as query param on GET /profiles/me still returns caller's own profile
    spoof_get = client.get("/profiles/me?userId=org-a", headers=auth_header("req-b", "Requester"))
    assert spoof_get.status_code == 200
    assert spoof_get.json()["userId"] == "req-b"
    assert spoof_get.json()["organisationId"] is None

    # No route exists to read another user's profile directly
    other_route = client.get("/profiles/org-a", headers=auth_header("req-b", "Requester"))
    assert other_route.status_code == 404

    # Attempting to target another userId or forge protected fields in PUT /profiles/me leaves both unchanged
    spoof_put = client.put(
        "/profiles/me",
        headers=auth_header("org-a", "Organisation"),
        json={
            "userId": "req-b",
            "displayName": "Updated Org A",
            "region": "BHOPAL",
            "role": "REQUESTER",
            "organisationId": "ORG_FORGED",
            "membershipRole": "member",
        },
    )
    assert spoof_put.status_code == 200
    updated_org = spoof_put.json()
    assert updated_org["userId"] == "org-a"
    assert updated_org["role"] == "ORGANISATION"
    assert updated_org["organisationId"] == org_a["organisationId"]
    assert updated_org["membershipRole"] == "coordinator"
    assert updated_org["displayName"] == "Updated Org A"
    assert updated_org["region"] == "BHOPAL"

    # Verify req-b was untouched
    check_b = client.get("/profiles/me", headers=auth_header("req-b", "Requester")).json()
    assert check_b == req_b


def test_authorizer_context_extraction_and_role_mismatch(container: AppContainer, clock) -> None:
    future_exp = int(clock().timestamp()) + 3600
    past_exp = int(clock().timestamp()) - 10

    def event_with_claims(claims: dict) -> dict:
        return {"requestContext": {"authorizer": {"jwt": {"claims": claims}}}}

    # Valid list and API Gateway v2 stringified-list group claims
    id_req = extract_identity_from_authorizer_context(
        event_with_claims({"sub": "apigw-req", "cognito:groups": ["Requester"], "exp": future_exp})
    )
    assert id_req.user_id == "apigw-req"
    assert id_req.role == "REQUESTER"

    id_org = extract_identity_from_authorizer_context(
        event_with_claims({"sub": "apigw-org", "cognito:groups": "[Organisation]", "exp": str(future_exp)})
    )
    assert id_org.user_id == "apigw-org"
    assert id_org.role == "ORGANISATION"

    id_vol = extract_identity_from_authorizer_context(
        event_with_claims({"sub": "apigw-vol", "cognito:groups": "Volunteer"})
    )
    assert id_vol.user_id == "apigw-vol"
    assert id_vol.role == "VOLUNTEER"

    # Missing authorizer context must fail with 401 even if an unverified Authorization header is present
    with pytest.raises(UnauthenticatedError):
        extract_identity_from_authorizer_context(
            {"headers": {"authorization": "Bearer dev:spoof:Organisation"}}
        )

    for bad_event in [
        {},
        {"requestContext": {}},
        {"requestContext": {"authorizer": {}}},
        {"requestContext": {"authorizer": {"jwt": {}}}},
        event_with_claims({"cognito:groups": ["Requester"]}),
        event_with_claims({"sub": "   ", "cognito:groups": ["Requester"]}),
        event_with_claims({"sub": "exp-int", "cognito:groups": ["Requester"], "exp": past_exp}),
        event_with_claims({"sub": "exp-str", "cognito:groups": ["Requester"], "exp": str(past_exp)}),
        event_with_claims({"sub": "exp-bad", "cognito:groups": ["Requester"], "exp": "not-a-timestamp"}),
    ]:
        with pytest.raises(UnauthenticatedError):
            extract_identity_from_authorizer_context(bad_event)

    # Missing, multiple, duplicate, unknown, or invalid group claims must fail with 403
    for bad_groups in [
        None,
        [],
        "",
        "[]",
        ["Admin"],
        "[Coordinator]",
        ["Requester", "Volunteer"],
        "[Requester Volunteer]",
        "[Requester, Volunteer]",
        ["Requester", "Requester"],
        ["Requester", 123],
        ["Requester", ""],
    ]:
        claims = {"sub": "group-check"}
        if bad_groups is not None:
            claims["cognito:groups"] = bad_groups
        with pytest.raises(ForbiddenError):
            extract_identity_from_authorizer_context(event_with_claims(claims))

    # Bootstrapping via verified authorizer identity and rejecting role mismatch
    profile = container.profiles.get_or_create_profile(id_req)
    assert profile.role == "REQUESTER"
    assert profile.organisation_id is None

    mismatched_id = extract_identity_from_authorizer_context(
        event_with_claims({"sub": "apigw-req", "cognito:groups": ["Organisation"]})
    )
    with pytest.raises(ForbiddenError):
        verify_profile_matches_identity(profile, mismatched_id)
    with pytest.raises(ForbiddenError):
        container.profiles.get_or_create_profile(mismatched_id)
