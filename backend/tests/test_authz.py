"""Tests for local authentication, profile bootstrap, and role/ownership permissions."""

from __future__ import annotations

import base64
import json

import pytest
from fastapi.testclient import TestClient

from src.common.auth import (
    AUTH_MODE_AWS,
    AUTH_MODE_LOCAL,
    MISSING_REGION_MESSAGE,
    authenticate_request,
    parse_api_gateway_event_identity,
    parse_jwt_claims,
    resolve_auth_mode,
)
from src.common.errors import ForbiddenError, UnauthenticatedError
from src.container import AppContainer
from src.main import create_app
from src.models import Profile
from src.repositories.profiles_repo import (
    DynamoDBProfilesRepository,
    profile_to_dynamodb_item,
)
from tests.conftest import auth_header, cognito_claims, new_uuid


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
    claims = json.dumps(
        cognito_claims(
            "req-exp",
            "Requester",
            name="Expired User",
            email="expired@example.org",
            exp=past_exp,
        )
    )
    b64 = base64.urlsafe_b64encode(claims.encode("utf-8")).decode("ascii").rstrip("=")
    res = client.get("/profiles/me", headers={"Authorization": f"Bearer {b64}"})
    assert res.status_code == 401
    assert res.json()["error"] == "UNAUTHENTICATED"


def _b64_claims(claims: dict[str, object]) -> str:
    raw = json.dumps(claims).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def test_cognito_jwt_claims_validation(clock) -> None:
    future_exp = int(clock().timestamp()) + 3600
    event = {
        "requestContext": {
            "authorizer": {
                "jwt": {
                    "claims": cognito_claims(
                        "sub-cog-1",
                        "Organisation",
                        name="  Winter Aid  ",
                        email="coord@example.org",
                        exp=future_exp,
                    )
                }
            }
        }
    }
    identity = parse_api_gateway_event_identity(event)
    assert identity.user_id == "sub-cog-1"
    assert identity.role == "ORGANISATION"
    assert identity.groups == ("Organisation",)
    assert identity.name == "  Winter Aid  "
    assert identity.email == "coord@example.org"

    # Supported group representations: list, tuple, plain string, JSON-array string, bracketed string
    for raw_groups, expected_role, expected_group in [
        (["Volunteer"], "VOLUNTEER", "Volunteer"),
        (("Requester",), "REQUESTER", "Requester"),
        ("Requester", "REQUESTER", "Requester"),
        ('["Volunteer"]', "VOLUNTEER", "Volunteer"),
        ("[Volunteer]", "VOLUNTEER", "Volunteer"),
    ]:
        parsed_identity = parse_jwt_claims(
            {
                "sub": "sub-cog-group",
                "token_use": "id",
                "cognito:groups": raw_groups,
                "email": "vol@example.org",
            }
        )
        assert parsed_identity.role == expected_role
        assert parsed_identity.groups == (expected_group,)

    # Missing sub -> UnauthenticatedError (401)
    with pytest.raises(UnauthenticatedError):
        parse_jwt_claims({"token_use": "id", "cognito:groups": ["Requester"], "name": "Asha"})

    # Invalid / missing token_use (e.g., access token) -> UnauthenticatedError (401)
    with pytest.raises(UnauthenticatedError):
        parse_jwt_claims({"sub": "u1", "token_use": "access", "cognito:groups": ["Requester"]})
    with pytest.raises(UnauthenticatedError):
        parse_jwt_claims({"sub": "u1", "cognito:groups": ["Requester"]})

    # Missing, empty, malformed JSON, multiple, or unknown role groups -> ForbiddenError (403)
    for bad_groups in [
        None,
        [],
        "",
        "   ",
        "[]",
        '[]',
        '["Volunteer"',
        '["Volunteer",]',
        "['Volunteer']",
        '"Volunteer"',
        "[Volunteer] extra",
        ["Requester", 123],
        '["Requester", 123]',
        '["Requester", "Volunteer"]',
        ["Requester", "Volunteer"],
        "[Requester Volunteer]",
        '["Admin"]',
        "[Coordinator]",
        "Admin",
    ]:
        claims_obj: dict[str, object] = {"sub": "u1", "token_use": "id"}
        if bad_groups is not None:
            claims_obj["cognito:groups"] = bad_groups
        with pytest.raises(ForbiddenError):
            parse_jwt_claims(claims_obj)


def test_auth_mode_separation_and_fail_closed_aws_mode(monkeypatch, clock) -> None:
    # Default outside AWS is local mode
    monkeypatch.delenv("WARMSIGNAL_AUTH_MODE", raising=False)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    monkeypatch.delenv("AWS_EXECUTION_ENV", raising=False)
    assert resolve_auth_mode() == AUTH_MODE_LOCAL

    # Outside AWS, explicit/environment config works as expected
    monkeypatch.setenv("WARMSIGNAL_AUTH_MODE", "aws")
    assert resolve_auth_mode() == AUTH_MODE_AWS
    assert resolve_auth_mode("local") == AUTH_MODE_LOCAL
    monkeypatch.delenv("WARMSIGNAL_AUTH_MODE", raising=False)

    # Lambda runtime environment automatically selects strict AWS mode
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "WarmSignal-dev-profiles")
    assert resolve_auth_mode() == AUTH_MODE_AWS
    assert resolve_auth_mode(AUTH_MODE_AWS) == AUTH_MODE_AWS

    # Local mode override via env or explicit_mode must fail closed in AWS runtime
    monkeypatch.setenv("WARMSIGNAL_AUTH_MODE", "local")
    with pytest.raises(ValueError):
        resolve_auth_mode()
    monkeypatch.delenv("WARMSIGNAL_AUTH_MODE", raising=False)
    with pytest.raises(ValueError):
        resolve_auth_mode(AUTH_MODE_LOCAL)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)

    # AWS_EXECUTION_ENV also triggers strict AWS runtime precedence
    monkeypatch.setenv("AWS_EXECUTION_ENV", "AWS_Lambda_python3.12")
    assert resolve_auth_mode() == AUTH_MODE_AWS
    monkeypatch.setenv("WARMSIGNAL_AUTH_MODE", "local")
    with pytest.raises(ValueError):
        resolve_auth_mode()
    monkeypatch.delenv("WARMSIGNAL_AUTH_MODE", raising=False)
    with pytest.raises(ValueError):
        resolve_auth_mode("local")
    monkeypatch.delenv("AWS_EXECUTION_ENV", raising=False)

    # Invalid explicit mode fails closed
    monkeypatch.setenv("WARMSIGNAL_AUTH_MODE", "unsafe")
    with pytest.raises(ValueError):
        resolve_auth_mode()
    monkeypatch.delenv("WARMSIGNAL_AUTH_MODE", raising=False)

    # Local mode accepts dev: token
    local_id = authenticate_request(AUTH_MODE_LOCAL, authorization="Bearer dev:req-1:Requester")
    assert local_id.user_id == "req-1"
    assert local_id.role == "REQUESTER"

    # AWS mode rejects dev: token and missing API Gateway claims (never falls back to dev:)
    with pytest.raises(UnauthenticatedError):
        authenticate_request(AUTH_MODE_AWS, authorization="Bearer dev:req-1:Requester", aws_event=None)
    with pytest.raises(UnauthenticatedError):
        authenticate_request(
            AUTH_MODE_AWS,
            authorization="Bearer dev:req-1:Requester",
            aws_event={"requestContext": {}},
        )

    # End-to-end FastAPI container in AWS mode rejects dev: token with 401 UNAUTHENTICATED
    aws_container = AppContainer(auth_mode=AUTH_MODE_AWS)
    aws_client = create_app(container=aws_container)
    test_aws = TestClient(aws_client)
    res_dev = test_aws.get("/profiles/me", headers=auth_header("req-1", "Requester"))
    assert res_dev.status_code == 401
    assert res_dev.json()["error"] == "UNAUTHENTICATED"

    # Trusted AWS claims path requires valid numeric future exp
    now_ts = int(clock().timestamp())
    for bad_claims in [
        cognito_claims("aws-no-exp", "Requester", name="No Exp", email="noexp@example.org"),
        cognito_claims("aws-none-exp", "Requester", name="None Exp", email="none@example.org", exp=None),
        {**cognito_claims("aws-str-exp", "Requester", email="str@example.org"), "exp": str(now_ts + 300)},
        {**cognito_claims("aws-bad-exp", "Requester", email="bad@example.org"), "exp": "invalid"},
        {**cognito_claims("aws-bool-exp", "Requester", email="bool@example.org"), "exp": True},
        {**cognito_claims("aws-nan-exp", "Requester", email="nan@example.org"), "exp": float("nan")},
        {**cognito_claims("aws-huge-exp", "Requester", email="huge@example.org"), "exp": 10**400},
        cognito_claims("aws-past-exp", "Requester", email="past@example.org", exp=now_ts),
        cognito_claims("aws-old-exp", "Requester", email="old@example.org", exp=now_ts - 10),
    ]:
        with pytest.raises(UnauthenticatedError):
            parse_api_gateway_event_identity(
                {"requestContext": {"authorizer": {"jwt": {"claims": bad_claims}}}}
            )

    # AWS mode authenticates via trusted API Gateway scope["aws.event"] claims without Authorization fallback
    aws_event = {
        "requestContext": {
            "authorizer": {
                "jwt": {
                    "claims": cognito_claims(
                        "aws-sub-1",
                        "Requester",
                        name="AWS Requester",
                        email="aws@example.org",
                        exp=now_ts + 3600,
                    )
                }
            }
        }
    }
    aws_id = authenticate_request(AUTH_MODE_AWS, authorization=None, aws_event=aws_event)
    assert aws_id.user_id == "aws-sub-1"
    assert aws_id.role == "REQUESTER"
    assert aws_id.groups == ("Requester",)

    # End-to-end FastAPI dependency path in AWS mode uses scope["aws.event"] and bootstraps profile
    async def inject_aws_event(scope, receive, send):
        patched_scope = dict(scope)
        patched_scope["aws.event"] = aws_event
        await aws_client(patched_scope, receive, send)

    aws_event_client = TestClient(inject_aws_event)
    res_aws_ok = aws_event_client.get("/profiles/me")
    assert res_aws_ok.status_code == 200
    assert res_aws_ok.json()["userId"] == "aws-sub-1"
    assert res_aws_ok.json()["role"] == "REQUESTER"
    assert res_aws_ok.json()["displayName"] == "AWS Requester"
    assert res_aws_ok.json()["region"] is None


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


def test_display_name_bootstrap_resolution_fallback_and_rejection(
    client: TestClient,
    container: AppContainer,
) -> None:
    # 1. Trimmed Cognito name is preferred and region starts null
    tok_name = _b64_claims(
        cognito_claims(
            "cog-name-1",
            "Requester",
            name="  Asha Collective  ",
            email="ignored_prefix@example.org",
        )
    )
    r1 = client.get("/profiles/me", headers={"Authorization": f"Bearer {tok_name}"})
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["displayName"] == "Asha Collective"
    assert b1["region"] is None
    assert b1["organisationId"] is None
    assert b1["membershipRole"] is None

    # 2. Email prefix fallback when name is absent or invalid (>80 chars, never truncated)
    tok_email = _b64_claims(
        cognito_claims(
            "cog-email-2",
            "Volunteer",
            name="X" * 81,
            email="  rohan.aid@example.org  ",
        )
    )
    r2 = client.get("/profiles/me", headers={"Authorization": f"Bearer {tok_email}"})
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["displayName"] == "rohan.aid"
    assert b2["region"] is None
    assert b2["availability"] == "AVAILABLE"
    assert b2["organisationId"] is None

    # 3. Invalid/missing name AND invalid/missing email prefix -> 400 VALIDATION_ERROR and NO profile created
    for bad_sub, bad_claims in [
        ("cog-bad-1", cognito_claims("cog-bad-1", "Requester")),
        ("cog-bad-2", cognito_claims("cog-bad-2", "Requester", name="   ", email="@example.org")),
        (
            "cog-bad-3",
            cognito_claims(
                "cog-bad-3",
                "Organisation",
                name="N" * 81,
                email=("p" * 81) + "@example.org",
            ),
        ),
    ]:
        bad_tok = _b64_claims(bad_claims)
        res = client.get("/profiles/me", headers={"Authorization": f"Bearer {bad_tok}"})
        assert res.status_code == 400
        assert res.json()["error"] == "VALIDATION_ERROR"
        assert container.profiles_repo.get_by_user_id(bad_sub) is None

    # 4. Profile/group role mismatch on Cognito claims returns 403 FORBIDDEN
    mismatch_tok = _b64_claims(
        cognito_claims("cog-name-1", "Volunteer", name="Asha Collective", email="a@example.org")
    )
    mismatch = client.get("/profiles/me", headers={"Authorization": f"Bearer {mismatch_tok}"})
    assert mismatch.status_code == 403
    assert mismatch.json()["error"] == "FORBIDDEN"


def test_region_gates_block_actions_until_profile_region_is_set(
    client: TestClient,
    container: AppContainer,
    bootstrap_profile,
) -> None:
    req_tok = _b64_claims(
        cognito_claims("gate-req", "Requester", name="Gate Requester", email="req@example.org")
    )
    org_tok = _b64_claims(
        cognito_claims("gate-org", "Organisation", name="Gate Org", email="org@example.org")
    )
    vol_tok = _b64_claims(
        cognito_claims("gate-vol", "Volunteer", name="Gate Volunteer", email="vol@example.org")
    )
    req_headers = {"Authorization": f"Bearer {req_tok}"}
    org_headers = {"Authorization": f"Bearer {org_tok}"}
    vol_headers = {"Authorization": f"Bearer {vol_tok}"}

    # Bootstrap all three without setting region
    assert client.get("/profiles/me", headers=req_headers).json()["region"] is None
    assert client.get("/profiles/me", headers=org_headers).json()["region"] is None
    assert client.get("/profiles/me", headers=vol_headers).json()["region"] is None

    # 1. Requester POST /requests blocked when region is unset
    bad_req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 5},
    )
    assert bad_req.status_code == 400
    assert bad_req.json() == {"error": "VALIDATION_ERROR", "message": MISSING_REGION_MESSAGE}

    # 2. Organisation POST /inventory blocked when region is unset
    bad_inv = client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 25},
    )
    assert bad_inv.status_code == 400
    assert bad_inv.json() == {"error": "VALIDATION_ERROR", "message": MISSING_REGION_MESSAGE}

    # Set requester & org regions via PUT /profiles/me, create inventory + request + allocation
    assert client.put("/profiles/me", headers=req_headers, json={"region": "BHOPAL"}).status_code == 200
    assert client.put("/profiles/me", headers=org_headers, json={"region": "BHOPAL"}).status_code == 200

    # Prepare a delivery offer for a volunteer, then clear volunteer's region to test accept gate
    bootstrap_profile("gate-vol-helper", "Volunteer", "Helper", "JAIPUR")
    assert client.post(
        "/inventory",
        headers=org_headers,
        json={"region": "BHOPAL", "itemType": "BLANKETS", "availableQty": 25},
    ).status_code == 201
    created_req = client.post(
        "/requests",
        headers={**req_headers, "Idempotency-Key": new_uuid()},
        json={"region": "BHOPAL", "itemType": "BLANKETS", "quantity": 5},
    )
    assert created_req.status_code == 201
    alloc = client.post(
        f"/requests/{created_req.json()['requestId']}/allocation",
        headers={**org_headers, "Idempotency-Key": new_uuid()},
    ).json()
    assert alloc["assignment"] is None

    # Assign gate-vol only after setting region, then simulate unset region before accept
    assert client.put("/profiles/me", headers=vol_headers, json={"region": "BHOPAL"}).status_code == 200
    assigned = client.post(
        f"/requests/{created_req.json()['requestId']}/assignments",
        headers=org_headers,
        json={"volunteerId": "gate-vol"},
    )
    assert assigned.status_code == 200
    delivery_id = assigned.json()["deliveryId"]

    stored_vol = container.profiles_repo.get_by_user_id("gate-vol")
    assert stored_vol is not None
    stored_vol.region = None
    container.profiles_repo.save(stored_vol)

    # 3. Volunteer POST /deliveries/{deliveryId}/accept blocked when region is unset
    bad_accept = client.post(f"/deliveries/{delivery_id}/accept", headers=vol_headers)
    assert bad_accept.status_code == 400
    assert bad_accept.json() == {"error": "VALIDATION_ERROR", "message": MISSING_REGION_MESSAGE}

    # Once region is set back via PUT /profiles/me, accept succeeds
    assert client.put("/profiles/me", headers=vol_headers, json={"region": "BHOPAL"}).status_code == 200
    ok_accept = client.post(f"/deliveries/{delivery_id}/accept", headers=vol_headers)
    assert ok_accept.status_code == 200
    assert ok_accept.json()["status"] == "ACCEPTED"


class _FakeConditionalFailed(Exception):
    def __init__(self) -> None:
        super().__init__("ConditionalCheckFailedException")
        self.response = {"Error": {"Code": "ConditionalCheckFailedException"}}


class _FakeDynamoProfilesTable:
    """In-memory fake enforcing DynamoDB ConditionExpression and sparse GSIs."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, object]] = {}
        self.get_item_calls: list[dict[str, object]] = []

    def get_item(self, *, Key: dict[str, str], ConsistentRead: bool = False) -> dict[str, object]:
        self.get_item_calls.append({"Key": dict(Key), "ConsistentRead": ConsistentRead})
        item = self.items.get(Key["userId"])
        return {"Item": dict(item)} if item is not None else {}

    def put_item(
        self,
        *,
        Item: dict[str, object],
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: dict[str, str] | None = None,
        ExpressionAttributeValues: dict[str, object] | None = None,
    ) -> dict[str, object]:
        user_id = str(Item["userId"])
        existing = self.items.get(user_id)
        if ConditionExpression == "attribute_not_exists(userId)" and existing is not None:
            raise _FakeConditionalFailed()
        if ConditionExpression == "attribute_exists(userId) AND #version = :expected_version":
            assert ExpressionAttributeNames is not None and ExpressionAttributeValues is not None
            version_attr = ExpressionAttributeNames["#version"]
            expected = ExpressionAttributeValues[":expected_version"]
            if existing is None or existing.get(version_attr) != expected:
                raise _FakeConditionalFailed()
        if ConditionExpression == "attribute_exists(userId) AND attribute_not_exists(#version)":
            assert ExpressionAttributeNames is not None
            version_attr = ExpressionAttributeNames["#version"]
            if existing is None or version_attr in existing:
                raise _FakeConditionalFailed()
        self.items[user_id] = dict(Item)
        return {}

    def query(
        self,
        *,
        IndexName: str,
        KeyConditionExpression: str,  # noqa: ARG002
        ExpressionAttributeValues: dict[str, str],
    ) -> dict[str, object]:
        if IndexName == "ProfilesVolunteerIndex":
            pk = ExpressionAttributeValues[":pk"]
            sk_prefix = ExpressionAttributeValues[":sk_prefix"]
            matched = [
                dict(row)
                for row in self.items.values()
                if row.get("volunteerPk") == pk and str(row.get("volunteerSk", "")).startswith(sk_prefix)
            ]
            return {"Items": matched}
        if IndexName == "ProfilesOrganisationIndex":
            pk = ExpressionAttributeValues[":pk"]
            matched = [
                dict(row)
                for row in self.items.values()
                if row.get("organisationPk") == pk
            ]
            return {"Items": matched}
        raise ValueError(f"Unknown index {IndexName}")


def test_dynamodb_profiles_repository_sparse_gsi_and_conditional_create() -> None:
    fake_table = _FakeDynamoProfilesTable()
    repo = DynamoDBProfilesRepository(fake_table)

    vol = Profile(
        user_id="vol-dyn-1",
        role="VOLUNTEER",
        display_name="Rohan",
        region=None,
        availability="AVAILABLE",
        created_at="2026-12-18T10:00:00Z",
        updated_at="2026-12-18T10:00:00Z",
    )

    saved, created = repo.create_if_absent(vol)
    assert created is True
    assert saved.region is None

    # Sparse ProfilesVolunteerIndex keys must be omitted while region is unset
    raw_unset = fake_table.items["vol-dyn-1"]
    assert "volunteerPk" not in raw_unset
    assert "volunteerSk" not in raw_unset
    assert "region" not in raw_unset
    assert "organisationPk" not in raw_unset
    assert "organisationSk" not in raw_unset
    assert repo.find_available_volunteers("BHOPAL") == []

    # Conditional put prevents overwriting an existing userId
    duplicate = Profile(
        user_id="vol-dyn-1",
        role="VOLUNTEER",
        display_name="Overwrite Attempt",
        region="BHOPAL",
        availability="AVAILABLE",
    )
    existing, created_dup = repo.create_if_absent(duplicate)
    assert created_dup is False
    assert existing.display_name == "Rohan"
    assert existing.region is None

    # Direct read and collision recovery must both request ConsistentRead=True
    fetched = repo.get_by_user_id("vol-dyn-1")
    assert fetched is not None
    assert len(fake_table.get_item_calls) == 2
    assert all(call["ConsistentRead"] is True for call in fake_table.get_item_calls)

    # Setting a valid region populates sparse ProfilesVolunteerIndex per data-model.md
    vol.region = "BHOPAL"
    vol.updated_at = "2026-12-18T10:05:00Z"
    repo.save(vol)

    raw_set = fake_table.items["vol-dyn-1"]
    assert raw_set["volunteerPk"] == "REGION#BHOPAL#ROLE#VOLUNTEER"
    assert raw_set["volunteerSk"] == "AVAILABILITY#AVAILABLE#vol-dyn-1"
    found = repo.find_available_volunteers("BHOPAL")
    assert [p.user_id for p in found] == ["vol-dyn-1"]

    # Direct serialization helper must never emit placeholder keys when region is unset
    unset_serialized = profile_to_dynamodb_item(
        Profile(user_id="v2", role="VOLUNTEER", display_name="V2", region=None, availability="AVAILABLE")
    )
    assert "volunteerPk" not in unset_serialized
    assert "volunteerSk" not in unset_serialized

    # Organisation profile populates sparse ProfilesOrganisationIndex only
    org = Profile(
        user_id="org-dyn-1",
        role="ORGANISATION",
        membership_role="coordinator",
        organisation_id="ORG_ABC123",
        display_name="Winter Aid",
        region="BHOPAL",
    )
    repo.create_if_absent(org)
    raw_org = fake_table.items["org-dyn-1"]
    assert raw_org["organisationPk"] == "ORG#ORG_ABC123"
    assert raw_org["organisationSk"] == "org-dyn-1"
    assert "volunteerPk" not in raw_org
    assert [m.user_id for m in repo.list_by_organisation("ORG_ABC123")] == ["org-dyn-1"]
