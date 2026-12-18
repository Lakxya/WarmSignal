"""Local development authentication and authorization helpers.

This module implements a development-only mock identity mechanism via
`Authorization: Bearer <token>` so protected endpoints enforce `sub`,
group-to-role matching, profile ownership, and coordinator permission without
requiring Amazon Cognito or JWT verification in this local phase.

Supported local Bearer token formats:
1. Colon-delimited dev token:
   `dev:<userId>:<group>` or `dev:<userId>:<group1,group2>`
   Optional `:expired` suffix (e.g. `dev:user-1:Requester:expired`) simulates an expired token (401).
   Valid groups: `Requester`, `Organisation`, `Volunteer`.
2. JSON or base64url-encoded JSON claims object:
   `{"sub": "user-1", "cognito:groups": ["Requester"]}` (optional `"exp"` unix timestamp).
"""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Iterable

from src.common.errors import ForbiddenError, UnauthenticatedError
from src.common.time import utc_now
from src.common.validation import COGNITO_GROUP_TO_ROLE
from src.models import Profile


@dataclass(frozen=True)
class AuthIdentity:
    """Verified caller identity extracted from authorizer claims or local dev token."""

    user_id: str
    role: str
    groups: tuple[str, ...]
    display_name_hint: str | None = None
    region_hint: str | None = None


def _resolve_role_from_groups(groups: Iterable[Any]) -> tuple[str, tuple[str, ...]]:
    raw_items = list(groups)
    if not raw_items:
        raise ForbiddenError("Caller must belong to exactly one valid group (Requester, Organisation, or Volunteer).")
    cleaned: list[str] = []
    for item in raw_items:
        if not isinstance(item, str) or not item.strip():
            raise ForbiddenError("Caller group claim is invalid.")
        cleaned.append(item.strip())
    group_tuple = tuple(cleaned)
    if len(group_tuple) != 1:
        raise ForbiddenError("Caller must belong to exactly one valid group (Requester, Organisation, or Volunteer).")
    group = group_tuple[0]
    role = COGNITO_GROUP_TO_ROLE.get(group)
    if role is None:
        raise ForbiddenError("Caller group is not a recognised WarmSignal role.")
    return role, group_tuple


def _normalize_group_claim(raw_groups: Any) -> list[Any]:
    """Normalize `cognito:groups` from JWT claims or API Gateway HTTP API stringified lists."""
    if raw_groups is None:
        return []
    if isinstance(raw_groups, list):
        return raw_groups
    if isinstance(raw_groups, str):
        stripped = raw_groups.strip()
        if not stripped:
            return []
        if stripped.startswith("[") and stripped.endswith("]"):
            inner = stripped[1:-1].strip()
            if not inner:
                return []
            if "," in inner:
                return [part.strip().strip('"').strip("'") for part in inner.split(",")]
            return [part.strip().strip('"').strip("'") for part in inner.split()]
        if "," in stripped:
            return [part.strip() for part in stripped.split(",")]
        return [stripped]
    raise ForbiddenError("Caller group claim is invalid.")


def extract_identity_from_claims(claims: Mapping[str, Any]) -> AuthIdentity:
    """Validate verified JWT claims (e.g. from API Gateway JWT authorizer) into an AuthIdentity."""
    if not isinstance(claims, Mapping):
        raise UnauthenticatedError("Invalid authentication token.")

    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise UnauthenticatedError("Authentication token is missing subject.")

    exp = claims.get("exp")
    if exp is not None:
        if isinstance(exp, bool):
            raise UnauthenticatedError("Invalid token expiration.")
        if isinstance(exp, (int, float)):
            exp_ts = float(exp)
        elif isinstance(exp, str) and exp.strip():
            try:
                exp_ts = float(exp.strip())
            except ValueError as exc:
                raise UnauthenticatedError("Invalid token expiration.") from exc
        else:
            raise UnauthenticatedError("Invalid token expiration.")
        if exp_ts <= utc_now().timestamp():
            raise UnauthenticatedError("Authentication token has expired.")

    groups = _normalize_group_claim(claims.get("cognito:groups"))
    role, group_tuple = _resolve_role_from_groups(groups)
    display_name_hint = claims.get("displayName") or claims.get("name")
    region_hint = claims.get("region")
    return AuthIdentity(
        user_id=sub.strip(),
        role=role,
        groups=group_tuple,
        display_name_hint=display_name_hint if isinstance(display_name_hint, str) else None,
        region_hint=region_hint if isinstance(region_hint, str) else None,
    )


def extract_identity_from_authorizer_context(event: Mapping[str, Any]) -> AuthIdentity:
    """Extract verified caller identity solely from API Gateway HTTP API JWT authorizer context.

    Never reads or decodes an unverified `Authorization` header JWT.
    """
    if not isinstance(event, Mapping):
        raise UnauthenticatedError("Missing authentication context.")
    request_context = event.get("requestContext")
    if not isinstance(request_context, Mapping):
        raise UnauthenticatedError("Missing authentication context.")
    authorizer = request_context.get("authorizer")
    if not isinstance(authorizer, Mapping):
        raise UnauthenticatedError("Missing authentication context.")
    jwt_context = authorizer.get("jwt")
    if not isinstance(jwt_context, Mapping):
        raise UnauthenticatedError("Missing verified JWT authorizer context.")
    claims = jwt_context.get("claims")
    if not isinstance(claims, Mapping):
        raise UnauthenticatedError("Missing verified JWT claims.")
    return extract_identity_from_claims(claims)


def _parse_json_claims(raw_json: str) -> AuthIdentity:
    try:
        claims = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise UnauthenticatedError("Invalid authentication token.") from exc

    if not isinstance(claims, dict):
        raise UnauthenticatedError("Invalid authentication token.")

    return extract_identity_from_claims(claims)


def parse_dev_bearer_token(authorization_header: str | None) -> AuthIdentity:
    """Parse and validate a local development `Authorization: Bearer ...` header."""
    if not authorization_header or not isinstance(authorization_header, str):
        raise UnauthenticatedError("Missing Authorization header.")

    parts = authorization_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise UnauthenticatedError("Authorization header must use Bearer scheme.")

    token = parts[1].strip()
    if not token:
        raise UnauthenticatedError("Empty Bearer token.")

    if token.startswith("dev:"):
        segments = token.split(":")
        if len(segments) < 3 or len(segments) > 4:
            raise UnauthenticatedError("Malformed development token.")
        _, user_id, raw_groups = segments[0], segments[1].strip(), segments[2].strip()
        if not user_id:
            raise UnauthenticatedError("Development token is missing user id.")
        if len(segments) == 4:
            if segments[3].strip().lower() == "expired":
                raise UnauthenticatedError("Authentication token has expired.")
            raise UnauthenticatedError("Malformed development token.")
        groups = [g for g in raw_groups.split(",") if g.strip()] if raw_groups else []
        role, group_tuple = _resolve_role_from_groups(groups)
        return AuthIdentity(user_id=user_id, role=role, groups=group_tuple)

    if token.startswith("{"):
        return _parse_json_claims(token)

    if token.count(".") == 2:
        raise UnauthenticatedError("Unverified JWT tokens are not accepted; use the API Gateway JWT authorizer.")

    try:
        padded = token + "=" * (-len(token) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        return _parse_json_claims(decoded)
    except UnauthenticatedError:
        raise
    except ForbiddenError:
        raise
    except Exception as exc:
        raise UnauthenticatedError("Invalid authentication token.") from exc


def verify_profile_matches_identity(profile: Profile, identity: AuthIdentity) -> Profile:
    """Ensure the stored profile role matches the authenticated token group."""
    if profile.role != identity.role:
        raise ForbiddenError("Token role does not match stored profile role.")
    return profile


def require_role(profile: Profile, *allowed_roles: str) -> Profile:
    """Enforce that the caller holds one of the allowed application roles."""
    if profile.role not in allowed_roles:
        raise ForbiddenError(f"Action requires role in {', '.join(allowed_roles)}.")
    return profile


def require_coordinator(profile: Profile, organisation_id: str | None) -> Profile:
    """Enforce organisation membership and coordinator permission."""
    require_role(profile, "ORGANISATION")
    if not organisation_id or profile.organisation_id != organisation_id:
        raise ForbiddenError("Caller does not belong to the target organisation.")
    if profile.membership_role != "coordinator":
        raise ForbiddenError("Coordinator permission is required for this action.")
    return profile
