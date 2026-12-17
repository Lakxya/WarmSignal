"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from src.schemas import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, status_code=200)
def health_check() -> HealthResponse:
    """Unauthenticated liveness endpoint."""
    return HealthResponse(status="ok")
