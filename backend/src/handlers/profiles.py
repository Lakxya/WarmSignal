"""Profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.container import AppContainer, get_container, get_current_user
from src.models import Profile
from src.schemas import ProfileResponse, ProfileUpdateRequest

router = APIRouter(tags=["Profiles"])


@router.get("/profiles/me", response_model=ProfileResponse, status_code=200)
def get_my_profile(caller: Profile = Depends(get_current_user)) -> ProfileResponse:
    """Retrieve (and bootstrap on first call) the authenticated user's profile."""
    return ProfileResponse.from_domain(caller)


@router.put("/profiles/me", response_model=ProfileResponse, status_code=200)
def update_my_profile(
    body: ProfileUpdateRequest,
    caller: Profile = Depends(get_current_user),
    container: AppContainer = Depends(get_container),
) -> ProfileResponse:
    """Update editable fields (`displayName`, `region`, volunteer `availability`) on own profile."""
    updated = container.profiles.update_profile(
        caller,
        display_name=body.displayName,
        region=body.region,
        availability=body.availability,
    )
    return ProfileResponse.from_domain(updated)
