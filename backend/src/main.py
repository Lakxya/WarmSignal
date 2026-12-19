"""FastAPI application entry point for the local WarmSignal backend."""

from __future__ import annotations

import logging
from typing import Any, Sequence

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.common.errors import AppError
from src.common.logging import log_event
from src.common.responses import error_response_body
from src.container import AppContainer
from src.handlers import (
    allocations,
    assignments,
    deliveries,
    health,
    inventory,
    profiles,
    requests,
)


def create_app(
    container: Any | None = None,
    *,
    routers: Sequence[APIRouter] | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application with all routers and error handlers."""
    app = FastAPI(
        title="WarmSignal Local API",
        version="0.1.0",
        description=(
            "Local development backend for WarmSignal. "
            "Use `Authorization: Bearer dev:<userId>:<Group>` where `<Group>` is "
            "`Requester`, `Organisation`, or `Volunteer`."
        ),
    )

    app.state.container = container or AppContainer()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response_body(exc.error_code, exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else None
        msg = first.get("msg", "Request validation failed.") if isinstance(first, dict) else "Request validation failed."
        return JSONResponse(
            status_code=400,
            content=error_response_body("VALIDATION_ERROR", msg),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            400: "VALIDATION_ERROR",
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
        }
        error_code = code_map.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response_body(error_code, str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        log_event(
            "unhandled_exception",
            level=logging.ERROR,
            path=request.url.path,
            errorType=type(exc).__name__,
        )
        return JSONResponse(
            status_code=500,
            content=error_response_body("INTERNAL_ERROR", "Internal server error."),
        )

    active_routers = (
        routers
        if routers is not None
        else (
            health.router,
            profiles.router,
            requests.router,
            inventory.router,
            allocations.router,
            assignments.router,
            deliveries.router,
        )
    )
    for router in active_routers:
        app.include_router(router)

    return app


app = create_app()
