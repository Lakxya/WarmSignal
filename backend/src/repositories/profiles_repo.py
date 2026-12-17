"""Profiles repository interface and in-memory implementation."""

from __future__ import annotations

import copy
from typing import Protocol

from src.models import Profile
from src.repositories.transactions import InMemoryDataStore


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
            stored = copy.deepcopy(profile)
            self._store.profiles[stored.user_id] = stored
            return copy.deepcopy(stored), True

    def save(self, profile: Profile) -> Profile:
        with self._store.lock:
            stored = copy.deepcopy(profile)
            self._store.profiles[stored.user_id] = stored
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
