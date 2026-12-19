"""Focused tests for the Phase 2C Mangum profile Lambda integration."""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from mangum import Mangum

from src.common.errors import ConflictError
from src.container import AppContainer, AwsProfilesContainer
from src.handlers import profiles_lambda
from src.models import InventoryItem, Profile, SupplyRequest
from src.repositories.profiles_repo import DynamoDBProfilesRepository
from src.repositories.transactions import NoOpTransactionManager


class _FakeConditionalFailed(Exception):
    def __init__(self) -> None:
        super().__init__("ConditionalCheckFailedException")
        self.response = {"Error": {"Code": "ConditionalCheckFailedException"}}


class _FakeDynamoProfilesTable:
    """In-memory fake DynamoDB table tracking ConsistentRead and conditional writes."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.get_item_calls: list[dict[str, Any]] = []
        self.put_item_calls: list[dict[str, Any]] = []

    def get_item(self, *, Key: dict[str, str], ConsistentRead: bool = False) -> dict[str, Any]:
        self.get_item_calls.append({"Key": dict(Key), "ConsistentRead": ConsistentRead})
        item = self.items.get(Key["userId"])
        return {"Item": dict(item)} if item is not None else {}

    def put_item(
        self,
        *,
        Item: dict[str, Any],
        ConditionExpression: str | None = None,
        ExpressionAttributeNames: dict[str, str] | None = None,
        ExpressionAttributeValues: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.put_item_calls.append(
            {
                "userId": Item.get("userId"),
                "ConditionExpression": ConditionExpression,
                "ExpressionAttributeNames": dict(ExpressionAttributeNames or {}),
                "ExpressionAttributeValues": dict(ExpressionAttributeValues or {}),
            }
        )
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


def _http_api_v2_event(
    *,
    method: str,
    path: str,
    claims: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    request_context: dict[str, Any] = {
        "http": {
            "method": method,
            "path": path,
            "sourceIp": "127.0.0.1",
        }
    }
    if claims is not None:
        request_context["authorizer"] = {"jwt": {"claims": claims}}

    raw_headers = {"content-type": "application/json"}
    if headers:
        raw_headers.update(headers)

    return {
        "version": "2.0",
        "routeKey": f"{method} {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": raw_headers,
        "requestContext": request_context,
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }


def _future_exp(offset_seconds: int = 3600) -> int:
    return int(time.time()) + offset_seconds


def test_mangum_handler_construction_and_route_isolation() -> None:
    table = _FakeDynamoProfilesTable()
    container = AwsProfilesContainer(profiles_repo=DynamoDBProfilesRepository(table))
    handler = profiles_lambda.create_profiles_lambda_handler(container)

    assert isinstance(handler, Mangum)
    assert callable(profiles_lambda.lambda_handler)

    claims = {
        "sub": "vol-iso-1",
        "token_use": "id",
        "exp": _future_exp(),
        "cognito:groups": ["Volunteer"],
        "name": "Rohan",
    }

    # Unexposed FastAPI routes must not be reachable through the profiles Lambda.
    for blocked_method, blocked_path in (
        ("GET", "/health"),
        ("GET", "/requests/mine"),
        ("GET", "/inventory"),
    ):
        resp = handler(_http_api_v2_event(method=blocked_method, path=blocked_path, claims=claims), None)
        assert resp["statusCode"] == 404


def test_aws_profiles_container_requires_profiles_table(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PROFILES_TABLE", raising=False)
    with pytest.raises(ValueError, match="PROFILES_TABLE"):
        AwsProfilesContainer()


def test_lambda_handler_bootstrap_and_update_volunteer_sparse_gsi() -> None:
    table = _FakeDynamoProfilesTable()
    container = AwsProfilesContainer(
        profiles_repo=DynamoDBProfilesRepository(table),
        tx=NoOpTransactionManager(),
    )
    handler = profiles_lambda.create_profiles_lambda_handler(container)

    claims = {
        "sub": "vol-rohan-01",
        "token_use": "id",
        "exp": _future_exp(),
        "cognito:groups": ["Volunteer"],
        "name": "  Rohan  ",
        "email": "rohan@example.org",
    }

    get_resp = handler(_http_api_v2_event(method="GET", path="/profiles/me", claims=claims), None)
    assert get_resp["statusCode"] == 200
    profile_data = json.loads(get_resp["body"])
    assert profile_data == {
        "userId": "vol-rohan-01",
        "role": "VOLUNTEER",
        "membershipRole": None,
        "organisationId": None,
        "displayName": "Rohan",
        "region": None,
        "availability": "AVAILABLE",
    }

    # Verify strongly consistent DynamoDB read, conditional write, and omitted sparse GSI while region is None.
    assert any(call["ConsistentRead"] is True for call in table.get_item_calls)
    assert table.put_item_calls[0]["ConditionExpression"] == "attribute_not_exists(userId)"
    stored = table.items["vol-rohan-01"]
    assert "volunteerPk" not in stored
    assert "volunteerSk" not in stored
    assert "organisationId" not in stored
    assert "membershipRole" not in stored

    # PUT /profiles/me sets region, populates sparse GSI, and ignores forged immutable fields.
    put_resp = handler(
        _http_api_v2_event(
            method="PUT",
            path="/profiles/me",
            claims=claims,
            body={
                "displayName": "Rohan Sharma",
                "region": "BHOPAL",
                "role": "ORGANISATION",
                "organisationId": "ORG_FORGED",
                "membershipRole": "coordinator",
            },
        ),
        None,
    )
    assert put_resp["statusCode"] == 200
    updated_data = json.loads(put_resp["body"])
    assert updated_data["role"] == "VOLUNTEER"
    assert updated_data["organisationId"] is None
    assert updated_data["membershipRole"] is None
    assert updated_data["displayName"] == "Rohan Sharma"
    assert updated_data["region"] == "BHOPAL"

    updated_item = table.items["vol-rohan-01"]
    assert updated_item["volunteerPk"] == "REGION#BHOPAL#ROLE#VOLUNTEER"
    assert updated_item["volunteerSk"] == "AVAILABILITY#AVAILABLE#vol-rohan-01"


def test_lambda_organisation_bootstrap_email_prefix_and_invalid_name_rejected() -> None:
    table = _FakeDynamoProfilesTable()
    container = AwsProfilesContainer(profiles_repo=DynamoDBProfilesRepository(table))
    handler = profiles_lambda.create_profiles_lambda_handler(container)

    org_claims = {
        "sub": "org-wrb-01",
        "token_use": "id",
        "exp": _future_exp(),
        "cognito:groups": "[\"Organisation\"]",
        "name": "   ",
        "email": "warm.relief@example.org",
    }
    org_resp = handler(_http_api_v2_event(method="GET", path="/profiles/me", claims=org_claims), None)
    assert org_resp["statusCode"] == 200
    org_body = json.loads(org_resp["body"])
    assert org_body["role"] == "ORGANISATION"
    assert org_body["membershipRole"] == "coordinator"
    assert org_body["organisationId"]
    assert org_body["displayName"] == "warm.relief"
    assert org_body["region"] is None

    invalid_claims = {
        "sub": "req-bad-name",
        "token_use": "id",
        "exp": _future_exp(),
        "cognito:groups": ["Requester"],
    }
    bad_resp = handler(_http_api_v2_event(method="GET", path="/profiles/me", claims=invalid_claims), None)
    assert bad_resp["statusCode"] == 400
    assert json.loads(bad_resp["body"])["error"] == "VALIDATION_ERROR"
    assert "req-bad-name" not in table.items


def test_lambda_aws_auth_rejects_dev_tokens_and_invalid_claims() -> None:
    table = _FakeDynamoProfilesTable()
    container = AwsProfilesContainer(profiles_repo=DynamoDBProfilesRepository(table))
    handler = profiles_lambda.create_profiles_lambda_handler(container)

    # Local dev token without API Gateway JWT claims must be rejected with 401.
    dev_token_resp = handler(
        _http_api_v2_event(
            method="GET",
            path="/profiles/me",
            headers={"authorization": "Bearer dev:req-asha-01:Requester"},
        ),
        None,
    )
    assert dev_token_resp["statusCode"] == 401
    assert json.loads(dev_token_resp["body"])["error"] == "UNAUTHENTICATED"

    # Access token instead of ID token must be rejected.
    access_token_resp = handler(
        _http_api_v2_event(
            method="GET",
            path="/profiles/me",
            claims={
                "sub": "req-asha-01",
                "token_use": "access",
                "exp": _future_exp(),
                "cognito:groups": ["Requester"],
                "name": "Asha",
            },
        ),
        None,
    )
    assert access_token_resp["statusCode"] == 401

    # Expired token must be rejected.
    expired_resp = handler(
        _http_api_v2_event(
            method="GET",
            path="/profiles/me",
            claims={
                "sub": "req-asha-01",
                "token_use": "id",
                "exp": int(time.time()) - 10,
                "cognito:groups": ["Requester"],
                "name": "Asha",
            },
        ),
        None,
    )
    assert expired_resp["statusCode"] == 401

    # Profile role mismatch against stored DynamoDB profile must return 403.
    ok_resp = handler(
        _http_api_v2_event(
            method="GET",
            path="/profiles/me",
            claims={
                "sub": "req-asha-01",
                "token_use": "id",
                "exp": _future_exp(),
                "cognito:groups": ["Requester"],
                "name": "Asha",
            },
        ),
        None,
    )
    assert ok_resp["statusCode"] == 200

    mismatch_resp = handler(
        _http_api_v2_event(
            method="GET",
            path="/profiles/me",
            claims={
                "sub": "req-asha-01",
                "token_use": "id",
                "exp": _future_exp(),
                "cognito:groups": ["Volunteer"],
                "name": "Asha",
            },
        ),
        None,
    )
    assert mismatch_resp["statusCode"] == 403


def test_lambda_handler_entrypoint_caches_and_uses_aws_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    table = _FakeDynamoProfilesTable()
    repo = DynamoDBProfilesRepository(table)
    monkeypatch.setattr(profiles_lambda, "_cached_handler", None)
    monkeypatch.setattr(DynamoDBProfilesRepository, "from_table_name", classmethod(lambda cls: repo))

    try:
        event = _http_api_v2_event(
            method="GET",
            path="/profiles/me",
            claims={
                "sub": "req-entry-01",
                "token_use": "id",
                "exp": _future_exp(),
                "cognito:groups": ["Requester"],
                "name": "Asha",
            },
        )
        first = profiles_lambda.lambda_handler(event, None)
        second = profiles_lambda.lambda_handler(event, None)

        assert first["statusCode"] == 200
        assert second["statusCode"] == 200
        assert json.loads(first["body"])["userId"] == "req-entry-01"
        assert isinstance(profiles_lambda._cached_handler, Mangum)
    finally:
        monkeypatch.setattr(profiles_lambda, "_cached_handler", None)


def test_dynamodb_profile_optimistic_versioning_and_stale_write_rejection() -> None:
    table = _FakeDynamoProfilesTable()
    repo = DynamoDBProfilesRepository(table)
    container = AwsProfilesContainer(profiles_repo=repo, tx=NoOpTransactionManager())
    handler = profiles_lambda.create_profiles_lambda_handler(container)

    claims = {
        "sub": "vol-ver-01",
        "token_use": "id",
        "exp": _future_exp(),
        "cognito:groups": ["Volunteer"],
        "name": "Rohan",
    }

    # Bootstrap sets internal version=1 in DynamoDB without exposing it in public API responses.
    boot_resp = handler(_http_api_v2_event(method="GET", path="/profiles/me", claims=claims), None)
    assert boot_resp.get("statusCode") == 200
    boot_body = json.loads(boot_resp["body"])
    assert "version" not in boot_body
    assert table.items["vol-ver-01"]["version"] == 1

    # Self-service PUT increments version 1 -> 2, updates sparse GSI, and still omits version in JSON.
    put_resp = handler(
        _http_api_v2_event(
            method="PUT",
            path="/profiles/me",
            claims=claims,
            body={"region": "BHOPAL", "availability": "UNAVAILABLE"},
        ),
        None,
    )
    assert put_resp["statusCode"] == 200
    put_body = json.loads(put_resp["body"])
    assert "version" not in put_body
    assert table.items["vol-ver-01"]["version"] == 2
    assert table.items["vol-ver-01"]["volunteerPk"] == "REGION#BHOPAL#ROLE#VOLUNTEER"
    assert table.items["vol-ver-01"]["volunteerSk"] == "AVAILABILITY#UNAVAILABLE#vol-ver-01"

    # Two concurrent readers obtain version=2; first writer wins (2 -> 3), stale writer fails with 409.
    writer_a = repo.get_by_user_id("vol-ver-01")
    writer_b = repo.get_by_user_id("vol-ver-01")
    assert writer_a is not None and writer_b is not None
    assert writer_a.version == 2 and writer_b.version == 2

    writer_a.availability = "AVAILABLE"
    saved_a = repo.save(writer_a)
    assert saved_a.version == 3
    assert table.items["vol-ver-01"]["version"] == 3
    assert table.items["vol-ver-01"]["volunteerSk"] == "AVAILABILITY#AVAILABLE#vol-ver-01"

    writer_b.display_name = "Stale Overwrite"
    writer_b.region = "INDORE"
    with pytest.raises(ConflictError):
        repo.save(writer_b)

    # Stale writer version must not increment and DynamoDB state must remain winner's state.
    assert writer_b.version == 2
    assert table.items["vol-ver-01"]["version"] == 3
    assert table.items["vol-ver-01"]["displayName"] == "Rohan"
    assert table.items["vol-ver-01"]["region"] == "BHOPAL"
    assert table.items["vol-ver-01"]["volunteerSk"] == "AVAILABILITY#AVAILABLE#vol-ver-01"


def test_concurrent_self_service_update_cannot_overwrite_assignment_lock() -> None:
    table = _FakeDynamoProfilesTable()
    repo = DynamoDBProfilesRepository(table)
    created, _ = repo.create_if_absent(
        Profile(
            user_id="vol-race-01",
            role="VOLUNTEER",
            display_name="Rohan",
            region="BHOPAL",
            availability="AVAILABLE",
            created_at="2026-12-19T10:00:00Z",
            updated_at="2026-12-19T10:00:00Z",
        )
    )
    assert created.version == 1

    # Simulate ProfileService.update_profile reading v=1 (call #2 after get_current_user) right before
    # a concurrent assignment lock commits v=2.
    class _InterleavingRepo(DynamoDBProfilesRepository):
        def __init__(self, inner_table: _FakeDynamoProfilesTable) -> None:
            super().__init__(inner_table)
            self._read_count = 0

        def get_by_user_id(self, user_id: str) -> Profile | None:
            loaded = super().get_by_user_id(user_id)
            self._read_count += 1
            if self._read_count == 2 and loaded is not None:
                winner = Profile(
                    user_id=loaded.user_id,
                    role=loaded.role,
                    display_name=loaded.display_name,
                    region=loaded.region,
                    availability="OFFERED",
                    current_assignment_id="del-lock-1",
                    created_at=loaded.created_at,
                    updated_at="2026-12-19T10:01:00Z",
                    version=loaded.version,
                )
                super().save(winner)
            return loaded

    interleaving_repo = _InterleavingRepo(table)
    container = AwsProfilesContainer(profiles_repo=interleaving_repo, tx=NoOpTransactionManager())
    handler = profiles_lambda.create_profiles_lambda_handler(container)
    claims = {
        "sub": "vol-race-01",
        "token_use": "id",
        "exp": _future_exp(),
        "cognito:groups": ["Volunteer"],
        "name": "Rohan",
    }

    # Stale self-service PUT must fail with 409 CONFLICT and leave assignment lock untouched.
    race_resp = handler(
        _http_api_v2_event(
            method="PUT",
            path="/profiles/me",
            claims=claims,
            body={"availability": "UNAVAILABLE", "displayName": "Overwrite Attempt"},
        ),
        None,
    )
    assert race_resp["statusCode"] == 409
    assert json.loads(race_resp["body"])["error"] == "CONFLICT"

    stored = table.items["vol-race-01"]
    assert stored["version"] == 2
    assert stored["availability"] == "OFFERED"
    assert stored["currentAssignmentId"] == "del-lock-1"
    assert stored["displayName"] == "Rohan"
    assert stored["volunteerSk"] == "AVAILABILITY#OFFERED#vol-race-01"

    # Once locked, direct PUT /profiles/me cannot change availability or clear currentAssignmentId.
    locked_avail_resp = handler(
        _http_api_v2_event(
            method="PUT",
            path="/profiles/me",
            claims=claims,
            body={"availability": "AVAILABLE", "currentAssignmentId": None},
        ),
        None,
    )
    assert locked_avail_resp["statusCode"] == 409
    assert json.loads(locked_avail_resp["body"])["error"] == "ILLEGAL_TRANSITION"
    assert table.items["vol-race-01"]["availability"] == "OFFERED"
    assert table.items["vol-race-01"]["currentAssignmentId"] == "del-lock-1"


def test_concurrent_volunteer_state_changes_increment_version_and_block_stale_assignment() -> None:
    app_container = AppContainer()
    vol = Profile(
        user_id="vol-conc-1",
        role="VOLUNTEER",
        display_name="Meera",
        region="BHOPAL",
        availability="AVAILABLE",
        created_at="2026-12-19T10:00:00Z",
        updated_at="2026-12-19T10:00:00Z",
    )
    app_container.profiles_repo.create_if_absent(vol)
    org = Profile(
        user_id="org-conc-1",
        role="ORGANISATION",
        membership_role="coordinator",
        organisation_id="ORG_CONC",
        display_name="Warm Relief",
        region="BHOPAL",
    )
    app_container.profiles_repo.create_if_absent(org)
    app_container.inventory_repo.save(
        InventoryItem(
            inventory_id="inv-1",
            organisation_id="ORG_CONC",
            region="BHOPAL",
            item_type="BLANKETS",
            available_qty=0,
            reserved_qty=10,
        )
    )
    req = SupplyRequest(
        request_id="req-conc-1",
        requester_id="req-1",
        region="BHOPAL",
        item_type="BLANKETS",
        quantity=10,
        status="ALLOCATED",
        dispatch_status="READY",
        allocated_inventory_id="inv-1",
        allocated_organisation_id="ORG_CONC",
        allocated_quantity=10,
    )
    app_container.requests_repo.save(req)

    # First assignment offer advances volunteer version 1 -> 2, acceptance -> 3, completion -> 4.
    _, delivery = app_container.assignment.try_auto_assign("req-conc-1")
    assert delivery is not None
    after_offer = app_container.profiles_repo.get_by_user_id("vol-conc-1")
    assert after_offer is not None
    assert after_offer.version == 2
    assert after_offer.availability == "OFFERED"
    assert after_offer.current_assignment_id == delivery.delivery_id

    app_container.assignment.accept_delivery(after_offer, delivery.delivery_id)
    after_accept = app_container.profiles_repo.get_by_user_id("vol-conc-1")
    assert after_accept is not None
    assert after_accept.version == 3
    assert after_accept.availability == "ASSIGNED"

    # Volunteer toggles UNAVAILABLE concurrently after a stale snapshot is loaded -> stale save rejects.
    stale_snapshot = app_container.profiles_repo.get_by_user_id("vol-conc-1")
    assert stale_snapshot is not None
    app_container.assignment.complete_delivery(after_accept, delivery.delivery_id)
    after_complete = app_container.profiles_repo.get_by_user_id("vol-conc-1")
    assert after_complete is not None
    assert after_complete.version == 4
    assert after_complete.availability == "AVAILABLE"
    assert after_complete.current_assignment_id is None

    stale_snapshot.availability = "UNAVAILABLE"
    with pytest.raises(ConflictError):
        app_container.profiles_repo.save(stale_snapshot)

    # If volunteer goes UNAVAILABLE via ProfileService, a stale assignment save also fails instead of assigning.
    app_container.profiles.update_profile(after_complete, availability="UNAVAILABLE")
    toggled = app_container.profiles_repo.get_by_user_id("vol-conc-1")
    assert toggled is not None and toggled.version == 5 and toggled.availability == "UNAVAILABLE"

    with pytest.raises(ConflictError):
        app_container.profiles_repo.save(after_complete)


def test_legacy_dynamodb_profile_without_version_migrates_safely() -> None:
    table = _FakeDynamoProfilesTable()
    repo = DynamoDBProfilesRepository(table)

    # 1. Insert a legacy profile item directly into fake DynamoDB without a version attribute.
    table.items["req-legacy-01"] = {
        "userId": "req-legacy-01",
        "role": "REQUESTER",
        "displayName": "Legacy Asha",
        "region": "BHOPAL",
        "createdAt": "2026-12-17T10:00:00Z",
        "updatedAt": "2026-12-17T10:00:00Z",
    }

    # 2. Reading through DynamoDBProfilesRepository yields in-memory version 0.
    loaded = repo.get_by_user_id("req-legacy-01")
    stale_copy = repo.get_by_user_id("req-legacy-01")
    assert loaded is not None and stale_copy is not None
    assert loaded.version == 0
    assert stale_copy.version == 0

    # 3. Saving uses attribute_not_exists(#version) and migrates the item to version 1.
    loaded.display_name = "Migrated Asha"
    loaded.updated_at = "2026-12-19T12:00:00Z"
    saved = repo.save(loaded)

    assert len(table.put_item_calls) == 1
    put_call = table.put_item_calls[0]
    assert "attribute_not_exists(#version)" in str(put_call["ConditionExpression"])
    assert put_call["ExpressionAttributeNames"] == {"#version": "version"}

    # 4. Persisted DynamoDB item now stores version 1.
    assert saved.version == 1
    assert loaded.version == 1
    assert table.items["req-legacy-01"]["version"] == 1
    assert table.items["req-legacy-01"]["displayName"] == "Migrated Asha"

    # 5. Re-reading from DynamoDB returns version 1.
    reloaded = repo.get_by_user_id("req-legacy-01")
    assert reloaded is not None
    assert reloaded.version == 1
    assert reloaded.display_name == "Migrated Asha"

    # 6. Saving the stale version-0 copy fails with ConflictError and leaves persisted state untouched.
    stale_copy.display_name = "Stale Legacy Overwrite"
    with pytest.raises(ConflictError):
        repo.save(stale_copy)

    assert stale_copy.version == 0
    assert table.items["req-legacy-01"]["version"] == 1
    assert table.items["req-legacy-01"]["displayName"] == "Migrated Asha"
