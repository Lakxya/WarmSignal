"""Profile management and role bootstrap service."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from src.common.auth import AuthIdentity, verify_profile_matches_identity
from src.common.errors import ConflictError, IllegalTransitionError, ValidationError
from src.common.logging import log_event
from src.common.time import utc_now_str
from src.common.validation import MAX_DISPLAY_NAME_LEN, validate_display_name, validate_region
from src.models import Profile
from src.repositories.profiles_repo import ProfilesRepository
from src.repositories.transactions import TransactionManager
from src.services.transitions import validate_volunteer_availability_transition


def _resolve_bootstrap_display_name(identity: AuthIdentity) -> str:
    """Resolve bootstrap displayName from Cognito name or email prefix (1-80 chars)."""
    if isinstance(identity.name, str):
        trimmed_name = identity.name.strip()
        if 1 <= len(trimmed_name) <= MAX_DISPLAY_NAME_LEN:
            return trimmed_name

    if isinstance(identity.email, str):
        trimmed_email = identity.email.strip()
        if "@" in trimmed_email:
            email_prefix = trimmed_email.split("@", 1)[0].strip()
            if 1 <= len(email_prefix) <= MAX_DISPLAY_NAME_LEN:
                return email_prefix

    raise ValidationError(
        "A valid name or email prefix (1-80 characters) is required to bootstrap a profile."
    )


class ProfileService:
    """Handles profile bootstrap, retrieval, and self-service updates."""

    def __init__(self, profiles_repo: ProfilesRepository, tx: TransactionManager) -> None:
        self._profiles_repo = profiles_repo
        self._tx = tx

    def get_or_create_profile(self, identity: AuthIdentity) -> Profile:
        """Load the profile for `identity.user_id` or bootstrap it on first call."""
        with self._tx.atomic():
            existing = self._profiles_repo.get_by_user_id(identity.user_id)
            if existing is not None:
                return verify_profile_matches_identity(existing, identity)

            display_name = _resolve_bootstrap_display_name(identity)
            now = utc_now_str()

            organisation_id = f"ORG_{uuid4().hex[:8].upper()}" if identity.role == "ORGANISATION" else None
            membership_role = "coordinator" if identity.role == "ORGANISATION" else None
            availability = "AVAILABLE" if identity.role == "VOLUNTEER" else None

            profile = Profile(
                user_id=identity.user_id,
                role=identity.role,
                display_name=display_name,
                region=None,
                membership_role=membership_role,
                organisation_id=organisation_id,
                availability=availability,
                current_assignment_id=None,
                created_at=now,
                updated_at=now,
            )
            saved, created = self._profiles_repo.create_if_absent(profile)
            if created:
                log_event("profile_bootstrapped", userId=saved.user_id, role=saved.role)
            return verify_profile_matches_identity(saved, identity)

    def update_profile(
        self,
        caller: Profile,
        *,
        display_name: Any = None,
        region: Any = None,
        availability: Any = None,
    ) -> Profile:
        """Update editable fields on the authenticated user's profile."""
        with self._tx.atomic():
            profile = self._profiles_repo.get_by_user_id(caller.user_id)
            if profile is None:
                raise ConflictError("Profile no longer exists.")

            if display_name is not None:
                profile.display_name = validate_display_name(display_name)

            if region is not None:
                profile.region = validate_region(region)

            if availability is not None:
                if profile.role != "VOLUNTEER":
                    raise ValidationError("Only VOLUNTEER profiles may set availability.")
                if not isinstance(availability, str):
                    raise ValidationError("availability must be AVAILABLE or UNAVAILABLE.")
                if availability not in {"AVAILABLE", "UNAVAILABLE"}:
                    if availability in {"OFFERED", "ASSIGNED"}:
                        raise IllegalTransitionError("Volunteers may only toggle between AVAILABLE and UNAVAILABLE.")
                    raise ValidationError("availability must be AVAILABLE or UNAVAILABLE.")
                if profile.current_assignment_id is not None or profile.availability in {"OFFERED", "ASSIGNED"}:
                    raise IllegalTransitionError(
                        "Cannot change availability while an active offer or assignment lock exists."
                    )
                if availability != profile.availability:
                    validate_volunteer_availability_transition(profile.availability, availability)
                profile.availability = availability

            profile.updated_at = utc_now_str()
            saved = self._profiles_repo.save(profile)
            log_event("profile_updated", userId=saved.user_id, role=saved.role)
            return saved
