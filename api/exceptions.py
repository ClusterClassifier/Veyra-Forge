"""Uniform API exception classes and global FastAPI exception handlers."""

from __future__ import annotations

from typing import Any, Optional
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.schemas.common import APIErrorResponse
from veyra_forge.core.interfaces import (
    ApplianceModelError,
    ConfigurationError,
    ElectricalSolverError,
    FaultEngineError,
    GraphValidationError,
    PersistenceError,
    RegistryIdentityError,
    SchedulingTimingError,
    SensorActuatorError,
    VeyraForgeError,
)


class APIServiceError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_category: str = "API_ERROR",
        error_code: str = "BAD_REQUEST",
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_category = error_category
        self.error_code = error_code
        self.details = details or {}


def _request_id(request: Request) -> Optional[str]:
    return getattr(request.state, "request_id", None) or request.headers.get("X-Request-ID")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIServiceError)
    async def handle_api_error(request: Request, exc: APIServiceError) -> JSONResponse:
        body = APIErrorResponse(
            request_id=_request_id(request),
            error_category=exc.error_category,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        body = APIErrorResponse(
            request_id=_request_id(request),
            error_category="VALIDATION_ERROR",
            error_code="REQUEST_VALIDATION_FAILED",
            message="Request payload failed validation",
            details={"errors": exc.errors()},
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        body = APIErrorResponse(
            request_id=_request_id(request),
            error_category="HTTP_ERROR",
            error_code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(VeyraForgeError)
    async def handle_backend_error(request: Request, exc: VeyraForgeError) -> JSONResponse:
        status_code = 400
        if isinstance(exc, ConfigurationError):
            status_code = 422
        elif isinstance(exc, RegistryIdentityError):
            msg = str(exc).lower()
            status_code = 404 if "not found" in msg or "unknown" in msg else 409
        elif isinstance(exc, SchedulingTimingError):
            status_code = 409
        elif isinstance(exc, (GraphValidationError, FaultEngineError, SensorActuatorError)):
            status_code = 422
        elif isinstance(exc, PersistenceError):
            status_code = 400
        elif isinstance(exc, (ElectricalSolverError, ApplianceModelError)):
            status_code = 500

        body = APIErrorResponse(
            request_id=_request_id(request),
            error_category=exc.__class__.__name__,
            error_code=exc.__class__.__name__.upper(),
            message=str(exc),
        )
        return JSONResponse(status_code=status_code, content=body.model_dump())

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        body = APIErrorResponse(
            request_id=_request_id(request),
            error_category="INTERNAL_ERROR",
            error_code="UNEXPECTED_SERVER_ERROR",
            message="An internal server error occurred",
        )
        return JSONResponse(status_code=500, content=body.model_dump())
