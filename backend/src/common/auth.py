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
from dataclasses import dataclass
from typing import Iterable

from src.common.errors import ForbiddenError, UnauthenticatedError
from src.common.time import utc_now
from src.common.validation import COGNITO_GROUP_TO_ROLE
from src.models import Profile


@dataclass(frozen=True)
class AuthIdentity:
    """Verified caller identity extracted from the local dev Bearer token."""

    user_id: str
    role: str
    groups: tuple[str, ...]
    display_name_hint: str | None = None
    region_hint: str | None = None


def _resolve_role_from_groups(groups: Iterable[str]) -> tuple[str, tuple[str, ...]]:
    group_tuple = tuple(g.strip() for g in groups if isinstance(g, str) and g.strip())
    if len(group_tuple) != 1:
        raise ForbiddenError("Caller must belong to exactly one valid group (Requester, Organisation, or Volunteer).")
    group = group_tuple[0]
    role = COGNITO_GROUP_TO_ROLE.get(group)
    if role is None:
        raise ForbiddenError("Caller group is not a recognised WarmSignal role.")
    return role, group_tuple


def _parse_json_claims(raw_json: str) -> AuthIdentity:
    try:
        claims = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise UnauthenticatedError("Invalid authentication token.") from exc

    if not isinstance(claims, dict):
        raise UnauthenticatedError("Invalid authentication token.")

    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise UnauthenticatedError("Authentication token is missing subject.")

    exp = claims.get("exp")
    if exp is not None:
        if isinstance(exp, bool) or not isinstance(exp, (int, float)):
            raise UnauthenticatedError("Invalid token expiration.")
        if float(exp) <= utc_now().timestamp():
            raise UnauthenticatedError("Authentication token has expired.")

    raw_groups = claims.get("cognito:groups")
    if isinstance(raw_groups, str):
        groups = [raw_groups]
    elif isinstance(raw_groups, list):
        groups = [g for g in raw_groups if isinstance(g, str)]
    else:
        groups = []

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
