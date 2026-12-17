"""Shared pytest fixtures for WarmSignal backend tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable, Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.common.time import reset_clock, set_clock
from src.container import AppContainer
from src.main import create_app


class MutableClock:
    """Deterministic controllable UTC clock for testing expiry and deadlines."""

    def __init__(self, start: datetime | None = None) -> None:
        self.now = (start or datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)).replace(microsecond=0)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, *, minutes: int = 0, seconds: int = 0) -> datetime:
        self.now = self.now + timedelta(minutes=minutes, seconds=seconds)
        return self.now


@pytest.fixture()
def clock() -> Iterator[MutableClock]:
    clk = MutableClock()
    set_clock(clk)
    try:
        yield clk
    finally:
        reset_clock()


@pytest.fixture()
def container(clock: MutableClock) -> AppContainer:
    c = AppContainer()
    c.reset()
    return c


@pytest.fixture()
def client(container: AppContainer) -> TestClient:
    app = create_app(container=container)
    return TestClient(app)


def auth_header(user_id: str, group: str) -> dict[str, str]:
    """Build a local development Authorization header."""
    return {"Authorization": f"Bearer dev:{user_id}:{group}"}


def new_uuid() -> str:
    return str(uuid4())


@pytest.fixture()
def bootstrap_profile(client: TestClient) -> Callable[[str, str, str | None, str | None, str | None], dict]:
    """Helper fixture to bootstrap and optionally update a user profile."""

    def _create(
        user_id: str,
        group: str,
        display_name: str | None = None,
        region: str | None = None,
        availability: str | None = None,
    ) -> dict:
        headers = auth_header(user_id, group)
        res = client.get("/profiles/me", headers=headers)
        assert res.status_code == 200
        if display_name is not None or region is not None or availability is not None:
            payload = {}
            if display_name is not None:
                payload["displayName"] = display_name
            if region is not None:
                payload["region"] = region
            if availability is not None:
                payload["availability"] = availability
            res = client.put("/profiles/me", headers=headers, json=payload)
            assert res.status_code == 200
        return res.json()

    return _create
