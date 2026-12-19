"""Profiles repository interface, in-memory implementation, and DynamoDB implementation."""

from __future__ import annotations

import copy
import os
from typing import Any, Mapping, Protocol

from src.common.errors import ConflictError
from src.models import Profile
from src.repositories.transactions import InMemoryDataStore


def _is_conditional_check_failed(exc: Exception) -> bool:
    if exc.__class__.__name__ == "ConditionalCheckFailedException":
        return True
    response = getattr(exc, "response", None)
    if isinstance(response, Mapping):
        error = response.get("Error")
        if isinstance(error, Mapping) and error.get("Code") == "ConditionalCheckFailedException":
            return True
    return False


def profile_to_dynamodb_item(profile: Profile) -> dict[str, Any]:
    """Serialize a Profile to a DynamoDB item with sparse GSI keys per docs/data-model.md."""
    item: dict[str, Any] = {
        "userId": profile.user_id,
        "role": profile.role,
        "displayName": profile.display_name,
        "createdAt": profile.created_at,
        "updatedAt": profile.updated_at,
        "version": int(profile.version),
    }

    if profile.region:
        item["region"] = profile.region

    if profile.membership_role:
        item["membershipRole"] = profile.membership_role

    if profile.organisation_id:
        item["organisationId"] = profile.organisation_id
        item["organisationPk"] = f"ORG#{profile.organisation_id}"
        item["organisationSk"] = profile.user_id

    if profile.role == "VOLUNTEER":
        if profile.availability:
            item["availability"] = profile.availability
        if profile.current_assignment_id:
            item["currentAssignmentId"] = profile.current_assignment_id
        # Sparse ProfilesVolunteerIndex: omit keys completely when region is unset.
        if profile.region and profile.availability:
            item["volunteerPk"] = f"REGION#{profile.region}#ROLE#VOLUNTEER"
            item["volunteerSk"] = f"AVAILABILITY#{profile.availability}#{profile.user_id}"

    return item


def profile_from_dynamodb_item(item: Mapping[str, Any]) -> Profile:
    """Deserialize a DynamoDB item into a domain Profile."""
    raw_version = item.get("version")
    version = int(raw_version) if raw_version is not None else 0
    return Profile(
        user_id=str(item["userId"]),
        role=str(item["role"]),
        display_name=str(item["displayName"]),
        region=str(item["region"]) if item.get("region") is not None else None,
        membership_role=str(item["membershipRole"]) if item.get("membershipRole") is not None else None,
        organisation_id=str(item["organisationId"]) if item.get("organisationId") is not None else None,
        availability=str(item["availability"]) if item.get("availability") is not None else None,
        current_assignment_id=(
            str(item["currentAssignmentId"]) if item.get("currentAssignmentId") is not None else None
        ),
        created_at=str(item.get("createdAt", "")),
        updated_at=str(item.get("updatedAt", "")),
        version=version,
    )


class ProfilesRepository(Protocol):
    """Repository interface for user profiles."""

    def get_by_user_id(self, user_id: str) -> Profile | None: ...
    def create_if_absent(self, profile: Profile) -> tuple[Profile, bool]: ...
    def save(self, profile: Profile) -> Profile: ...
    def find_available_volunteers(self, region: str, exclude_ids: set[str] | None = None) -> list[Profile]: ...
    def list_by_organisation(self, organisation_id: str) -> list[Profile]: ...


class InMemoryProfilesRepository:
    """In-memory implementation of ProfilesRepository."""

    def __init__(self, store: InMemoryDataStore) -> None:
        self._store = store

    def get_by_user_id(self, user_id: str) -> Profile | None:
        with self._store.lock:
            profile = self._store.profiles.get(user_id)
            return copy.deepcopy(profile) if profile is not None else None

    def create_if_absent(self, profile: Profile) -> tuple[Profile, bool]:
        with self._store.lock:
            existing = self._store.profiles.get(profile.user_id)
            if existing is not None:
                return copy.deepcopy(existing), False
            initial_version = int(profile.version) if int(profile.version) >= 1 else 1
            stored = copy.deepcopy(profile)
            stored.version = initial_version
            self._store.profiles[stored.user_id] = stored
            profile.version = initial_version
            return copy.deepcopy(stored), True

    def save(self, profile: Profile) -> Profile:
        with self._store.lock:
            existing = self._store.profiles.get(profile.user_id)
            expected_version = int(profile.version)
            if existing is None or int(existing.version) != expected_version:
                raise ConflictError("Profile was modified concurrently; please retry with the latest state.")
            next_version = expected_version + 1
            stored = copy.deepcopy(profile)
            stored.version = next_version
            self._store.profiles[stored.user_id] = stored
            profile.version = next_version
            return copy.deepcopy(stored)

    def find_available_volunteers(self, region: str, exclude_ids: set[str] | None = None) -> list[Profile]:
        excluded = exclude_ids or set()
        with self._store.lock:
            matches = [
                copy.deepcopy(p)
                for p in self._store.profiles.values()
                if p.role == "VOLUNTEER"
                and p.region == region
                and p.availability == "AVAILABLE"
                and p.current_assignment_id is None
                and p.user_id not in excluded
            ]
        matches.sort(key=lambda p: p.user_id)
        return matches

    def list_by_organisation(self, organisation_id: str) -> list[Profile]:
        with self._store.lock:
            members = [
                copy.deepcopy(p)
                for p in self._store.profiles.values()
                if p.organisation_id == organisation_id
            ]
        members.sort(key=lambda p: p.user_id)
        return members


class DynamoDBProfilesRepository:
    """DynamoDB-backed implementation of ProfilesRepository using sparse GSIs."""

    def __init__(self, table: Any) -> None:
        self._table = table

    @classmethod
    def from_table_name(
        cls,
        table_name: str | None = None,
        *,
        region_name: str | None = None,
    ) -> "DynamoDBProfilesRepository":
        resolved_name = table_name or os.environ.get("PROFILES_TABLE")
        if not resolved_name:
            raise ValueError("PROFILES_TABLE environment variable or table_name is required.")
        import boto3  # Supplied by AWS Lambda Python 3.12 runtime

        resource_kwargs: dict[str, Any] = {}
        if region_name:
            resource_kwargs["region_name"] = region_name
        dynamodb = boto3.resource("dynamodb", **resource_kwargs)
        return cls(dynamodb.Table(resolved_name))

    def get_by_user_id(self, user_id: str) -> Profile | None:
        response = self._table.get_item(Key={"userId": user_id}, ConsistentRead=True)
        item = response.get("Item")
        return profile_from_dynamodb_item(item) if item is not None else None

    def create_if_absent(self, profile: Profile) -> tuple[Profile, bool]:
        initial_version = int(profile.version) if int(profile.version) >= 1 else 1
        to_create = copy.deepcopy(profile)
        to_create.version = initial_version
        item = profile_to_dynamodb_item(to_create)
        try:
            self._table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(userId)",
            )
            profile.version = initial_version
            return copy.deepcopy(to_create), True
        except Exception as exc:
            if not _is_conditional_check_failed(exc):
                raise
            existing = self.get_by_user_id(profile.user_id)
            if existing is None:
                raise
            return existing, False

    def save(self, profile: Profile) -> Profile:
        expected_version = int(profile.version)
        if expected_version < 0:
            raise ConflictError("Invalid profile version for conditional save.")
        next_version = expected_version + 1

        next_profile = copy.deepcopy(profile)
        next_profile.version = next_version
        item = profile_to_dynamodb_item(next_profile)

        if expected_version == 0:
            condition_expression = "attribute_exists(userId) AND attribute_not_exists(#version)"
            put_kwargs: dict[str, Any] = {
                "Item": item,
                "ConditionExpression": condition_expression,
                "ExpressionAttributeNames": {"#version": "version"},
            }
        else:
            condition_expression = "attribute_exists(userId) AND #version = :expected_version"
            put_kwargs = {
                "Item": item,
                "ConditionExpression": condition_expression,
                "ExpressionAttributeNames": {"#version": "version"},
                "ExpressionAttributeValues": {":expected_version": expected_version},
            }

        try:
            self._table.put_item(**put_kwargs)
        except Exception as exc:
            if _is_conditional_check_failed(exc):
                raise ConflictError(
                    "Profile was modified concurrently; please retry with the latest state."
                ) from exc
            raise

        profile.version = next_version
        return next_profile

    def _query_all(self, **query_kwargs: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        kwargs = dict(query_kwargs)
        while True:
            response = self._table.query(**kwargs)
            items.extend(response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            kwargs["ExclusiveStartKey"] = last_key
        return items

    def find_available_volunteers(self, region: str, exclude_ids: set[str] | None = None) -> list[Profile]:
        excluded = exclude_ids or set()
        raw_items = self._query_all(
            IndexName="ProfilesVolunteerIndex",
            KeyConditionExpression="volunteerPk = :pk AND begins_with(volunteerSk, :sk_prefix)",
            ExpressionAttributeValues={
                ":pk": f"REGION#{region}#ROLE#VOLUNTEER",
                ":sk_prefix": "AVAILABILITY#AVAILABLE#",
            },
        )
        matches = [
            profile_from_dynamodb_item(raw)
            for raw in raw_items
        ]
        filtered = [
            p
            for p in matches
            if p.role == "VOLUNTEER"
            and p.region == region
            and p.availability == "AVAILABLE"
            and p.current_assignment_id is None
            and p.user_id not in excluded
        ]
        filtered.sort(key=lambda p: p.user_id)
        return filtered

    def list_by_organisation(self, organisation_id: str) -> list[Profile]:
        raw_items = self._query_all(
            IndexName="ProfilesOrganisationIndex",
            KeyConditionExpression="organisationPk = :pk",
            ExpressionAttributeValues={":pk": f"ORG#{organisation_id}"},
        )
        members = [profile_from_dynamodb_item(raw) for raw in raw_items]
        members.sort(key=lambda p: p.user_id)
        return members
