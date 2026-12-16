"""Typed domain exceptions and unified API error response mapping."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from uap_api.core.logging import get_logger

logger = get_logger(__name__)


class ErrorDetailItem(BaseModel):
    """Structured detail entry for validation or dependency errors."""

    field: str
    message: str
    code: str | None = None


class ErrorBody(BaseModel):
    """Consistent error payload enclosed by ApiErrorResponse."""

    code: str
    message: str
    request_id: str | None = None
    details: list[ErrorDetailItem] | None = None


class ApiErrorResponse(BaseModel):
    """Top-level error envelope returned for all failed API requests."""

    error: ErrorBody


class AppError(Exception):
    """Base typed domain exception mapped to a sanitized HTTP error response."""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: list[ErrorDetailItem] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


class DependencyUnavailableError(AppError):
    """Raised when a required backend dependency fails a readiness check."""

    def __init__(
        self,
        *,
        message: str = "One or more dependencies are unavailable",
        details: list[ErrorDetailItem] | None = None,
    ) -> None:
        super().__init__(
            code="dependency_unavailable",
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
        )


def _extract_request_id(request: Request) -> str | None:
    """Safely read request_id from ASGI request state."""
    request_id = getattr(request.state, "request_id", None)
    return request_id if isinstance(request_id, str) else None


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str | None,
    details: list[ErrorDetailItem] | None = None,
) -> JSONResponse:
    """Serialize ApiErrorResponse into a JSONResponse."""
    payload = ApiErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            request_id=request_id,
            details=details,
        )
    )
    # Why: ServerErrorMiddleware runs outside RequestIDMiddleware, so attach header here too.
    headers = {"X-Request-ID": request_id} if request_id is not None else None
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(exclude_none=True),
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach unified domain, validation, HTTP, and fallback exception handlers."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            request_id=_extract_request_id(request),
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        details = [
            ErrorDetailItem(
                field=".".join(str(part) for part in err.get("loc", ())),
                message=str(err.get("msg", "Invalid input")),
                code=str(err.get("type", "validation_error")),
            )
            for err in exc.errors()
        ]
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="validation_error",
            message="Request validation failed",
            request_id=_extract_request_id(request),
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            code=f"http_{exc.status_code}",
            message=str(exc.detail),
            request_id=_extract_request_id(request),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = _extract_request_id(request)
        # Why: log only exception type internally and never expose stack traces to callers.
        logger.exception(
            "unhandled_exception",
            exc_type=type(exc).__name__,
            path=request.url.path,
            method=request.method,
            request_id=request_id,
        )
        return _error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_error",
            message="Internal server error",
            request_id=request_id,
        )
