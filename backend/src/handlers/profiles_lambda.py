"""AWS Lambda entry point for authenticated profile operations using Mangum."""

from __future__ import annotations

from typing import Any

from mangum import Mangum
from mangum.types import LifespanMode

from src.container import AwsProfilesContainer
from src.handlers import profiles
from src.main import create_app

_cached_handler: Mangum | None = None


def create_profiles_lambda_handler(
    container: AwsProfilesContainer | None = None,
    *,
    lifespan: LifespanMode = "off",
) -> Mangum:
    """Build a Mangum ASGI adapter exposing only GET/PUT /profiles/me in AWS mode."""
    resolved_container = container if container is not None else AwsProfilesContainer()
    app = create_app(container=resolved_container, routers=(profiles.router,))
    return Mangum(app, lifespan=lifespan)


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda entry point invoking the cached Mangum profile handler."""
    global _cached_handler
    if _cached_handler is None:
        _cached_handler = create_profiles_lambda_handler()
    return _cached_handler(event, context)
