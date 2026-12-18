"""Authentication and authorization helpers for Cognito JWT claims and local dev tokens.

Authentication modes:
1. `aws` — Trusts only API Gateway HTTP API JWT authorizer claims
   (`requestContext.authorizer.jwt.claims`) from a Cognito ID token (`token_use=id`).
   Never falls back to local `dev:` tokens. Fails closed if claims are missing or invalid.
2. `local` — Accepts local development Bearer tokens (`dev:<userId>:<group>` and
   local test JWT claim tokens) when running FastAPI locally outside AWS.
"""

from __future__ import annotations

import base64
import json
import math
import os
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from src.common.errors import ForbiddenError, UnauthenticatedError, ValidationError
from src.common.time import utc_now
from src.common.validation import COGNITO_GROUP_TO_ROLE, REGION_PATTERN
from src.models import Profile

MISSING_REGION_MESSAGE = "Set your region in your profile before performing this action."

AUTH_MODE_LOCAL = "local"
AUTH_MODE_AWS = "aws"
VALID_AUTH_MODES = frozenset({AUTH_MODE_LOCAL, AUTH_MODE_AWS})


@dataclass(frozen=True)
class AuthIdentity:
    """Verified caller identity extracted from Cognito JWT claims or local dev token."""

    user_id: str
    role: str
    groups: tuple[str, ...]
    name: str | None = None
    email: str | None = None


def _is_aws_runtime() -> bool:
    fn = os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    env = os.environ.get("AWS_EXECUTION_ENV")
    return bool((fn and fn.strip()) or (env and env.strip()))


def _normalize_auth_mode(raw: str) -> str:
    normalized = raw.strip().lower()
    if normalized not in VALID_AUTH_MODES:
        raise ValueError(
            f"Unsupported WARMSIGNAL_AUTH_MODE {raw!r}; expected 'local' or 'aws'."
        )
    return normalized


def resolve_auth_mode(explicit_mode: str | None = None) -> str:
    """Resolve the active authentication mode ('local' or 'aws'), with AWS runtime precedence."""
    in_aws = _is_aws_runtime()
    env_raw = os.environ.get("WARMSIGNAL_AUTH_MODE")

    if explicit_mode is not None:
        if not isinstance(explicit_mode, str) or not explicit_mode.strip():
            raise ValueError("Unsupported WARMSIGNAL_AUTH_MODE; expected 'local' or 'aws'.")
        explicit_norm = _normalize_auth_mode(explicit_mode)
    else:
        explicit_norm = None

    env_norm = _normalize_auth_mode(env_raw) if (env_raw is not None and env_raw.strip()) else None

    if in_aws:
        if explicit_norm == AUTH_MODE_LOCAL or env_norm == AUTH_MODE_LOCAL:
            raise ValueError("Local authentication mode is not permitted in AWS runtime.")
        return AUTH_MODE_AWS

    if explicit_norm is not None:
        return explicit_norm
    if env_norm is not None:
        return env_norm
    return AUTH_MODE_LOCAL


def _resolve_role_from_groups(groups: Iterable[str]) -> tuple[str, tuple[str, ...]]:
    group_tuple = tuple(g.strip() for g in groups if isinstance(g, str) and g.strip())
    if len(group_tuple) != 1:
        raise ForbiddenError("Caller must belong to exactly one valid group (Requester, Organisation, or Volunteer).")
    group = group_tuple[0]
    role = COGNITO_GROUP_TO_ROLE.get(group)
    if role is None:
        raise ForbiddenError("Caller group is not a recognised WarmSignal role.")
    return role, group_tuple


def _extract_groups(raw_groups: Any) -> list[str]:
    if isinstance(raw_groups, (list, tuple)):
        if not all(isinstance(g, str) for g in raw_groups):
            raise ForbiddenError("Caller group claim must contain strings only.")
        return list(raw_groups)

    if not isinstance(raw_groups, str):
        return []

    trimmed = raw_groups.strip()
    if not trimmed:
        return []

    if trimmed.startswith("[") and trimmed.endswith("]"):
        if '"' in trimmed or "'" in trimmed:
            try:
                parsed = json.loads(trimmed)
            except json.JSONDecodeError as exc:
                raise ForbiddenError("Malformed Cognito groups claim.") from exc
            if not isinstance(parsed, list) or not all(isinstance(g, str) for g in parsed):
                raise ForbiddenError("Cognito groups claim must be a JSON array of strings.")
            return parsed

        # Support unquoted bracketed format emitted by some API Gateway mappings (e.g. "[Volunteer]").
        inner = trimmed[1:-1].strip()
        if not inner:
            return []
        return [part for part in inner.replace(",", " ").split() if part]

    if trimmed.startswith("[") or trimmed.endswith("]") or '"' in trimmed or "'" in trimmed:
        raise ForbiddenError("Malformed Cognito groups claim.")

    return [trimmed]


def parse_jwt_claims(claims: Mapping[str, Any], *, require_exp: bool = False) -> AuthIdentity:
    """Validate Cognito ID-token claims and extract the caller identity."""
    if not isinstance(claims, Mapping):
        raise UnauthenticatedError("Invalid authentication claims.")

    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.strip():
        raise UnauthenticatedError("Authentication token is missing subject.")

    exp = claims.get("exp")
    if exp is None:
        if require_exp:
            raise UnauthenticatedError("Authentication token is missing expiration.")
    else:
        if isinstance(exp, bool) or not isinstance(exp, (int, float)):
            raise UnauthenticatedError("Invalid token expiration.")
        try:
            exp_ts = float(exp)
        except OverflowError as exc:
            raise UnauthenticatedError("Invalid token expiration.") from exc
        if not math.isfinite(exp_ts):
            raise UnauthenticatedError("Invalid token expiration.")
        if exp_ts <= utc_now().timestamp():
            raise UnauthenticatedError("Authentication token has expired.")

    token_use = claims.get("token_use")
    if token_use != "id":
        raise UnauthenticatedError("Authentication token must be a Cognito ID token (token_use=id).")

    groups = _extract_groups(claims.get("cognito:groups"))
    role, group_tuple = _resolve_role_from_groups(groups)

    raw_name = claims.get("name")
    raw_email = claims.get("email")
    return AuthIdentity(
        user_id=sub.strip(),
        role=role,
        groups=group_tuple,
        name=raw_name if isinstance(raw_name, str) else None,
        email=raw_email if isinstance(raw_email, str) else None,
    )


def parse_api_gateway_event_identity(event: Mapping[str, Any]) -> AuthIdentity:
    """Extract and validate Cognito ID-token identity from an HTTP API v2 Lambda event."""
    if not isinstance(event, Mapping):
        raise UnauthenticatedError("Missing request context.")
    request_context = event.get("requestContext")
    if not isinstance(request_context, Mapping):
        raise UnauthenticatedError("Missing request context.")
    authorizer = request_context.get("authorizer")
    if not isinstance(authorizer, Mapping):
        raise UnauthenticatedError("Missing authorizer context.")
    jwt_block = authorizer.get("jwt")
    if not isinstance(jwt_block, Mapping):
        raise UnauthenticatedError("Missing JWT authorizer claims.")
    claims = jwt_block.get("claims")
    if not isinstance(claims, Mapping):
        raise UnauthenticatedError("Missing JWT authorizer claims.")
    return parse_jwt_claims(claims, require_exp=True)


def _parse_json_claims(raw_json: str) -> AuthIdentity:
    try:
        claims = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise UnauthenticatedError("Invalid authentication token.") from exc
    if not isinstance(claims, Mapping):
        raise UnauthenticatedError("Invalid authentication token.")
    return parse_jwt_claims(claims)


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
        # Colon-delimited local dev tokens carry no email/name claims on the wire;
        # provide a deterministic local-dev email so ProfileService bootstrap remains strict.
        return AuthIdentity(
            user_id=user_id,
            role=role,
            groups=group_tuple,
            email=f"{user_id}@local.dev",
        )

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


def authenticate_request(
    auth_mode: str,
    *,
    authorization: str | None = None,
    aws_event: Mapping[str, Any] | None = None,
) -> AuthIdentity:
    """Authenticate a request strictly according to the active authentication mode."""
    if auth_mode == AUTH_MODE_AWS:
        if not isinstance(aws_event, Mapping):
            raise UnauthenticatedError("Missing API Gateway authorizer context.")
        return parse_api_gateway_event_identity(aws_event)
    if auth_mode == AUTH_MODE_LOCAL:
        return parse_dev_bearer_token(authorization)
    raise UnauthenticatedError("Unsupported authentication mode.")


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


def require_profile_region(profile: Profile) -> str:
    """Enforce that the caller has configured a valid profile region via PUT /profiles/me."""
    if not profile.region or not REGION_PATTERN.match(profile.region):
        raise ValidationError(MISSING_REGION_MESSAGE)
    return profile.region


def require_coordinator(profile: Profile, organisation_id: str | None) -> Profile:
    """Enforce organisation membership and coordinator permission."""
    require_role(profile, "ORGANISATION")
    if not organisation_id or profile.organisation_id != organisation_id:
        raise ForbiddenError("Caller does not belong to the target organisation.")
    if profile.membership_role != "coordinator":
        raise ForbiddenError("Coordinator permission is required for this action.")
    return profile
