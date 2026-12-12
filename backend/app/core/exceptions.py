"""Centralized domain exceptions and RFC 7807 FastAPI exception handlers."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.common import ProblemDetail

logger = logging.getLogger("legacyx.exceptions")


class LegacyXError(Exception):
    """Base application exception rendered as an RFC 7807 ProblemDetail."""

    def __init__(
        self,
        *,
        status_code: int,
        error_code: str,
        title: str,
        detail: str,
        error_type: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.error_code = error_code
        self.title = title
        self.detail = detail
        self.error_type = error_type or f"https://legacyx.dev/errors/{error_code.lower().replace('_', '-')}"
        self.extra = extra or {}


class DatabaseNotConfiguredError(LegacyXError):
    """Raised when persistence is requested without a configured PostgreSQL connection."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATABASE_NOT_CONFIGURED",
            title="PostgreSQL Database Not Configured",
            detail=detail
            or (
                "Persistent storage requires PostgreSQL. Set DATABASE_URL in .env "
                "and run 'alembic upgrade head' before invoking persistence endpoints."
            ),
        )


class DatabaseUnavailableError(LegacyXError):
    """Raised when PostgreSQL is configured but unreachable."""

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATABASE_UNAVAILABLE",
            title="PostgreSQL Database Unreachable",
            detail=detail
            or "Configured PostgreSQL database could not be reached. Verify the database service is running.",
        )


class UnsafeUploadError(LegacyXError):
    """Raised when an uploaded file or archive violates security constraints."""

    def __init__(self, detail: str, error_code: str = "UNSAFE_UPLOAD") -> None:
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code=error_code,
            title="Upload Security Validation Failed",
            detail=detail,
        )


def _trace_id_from_request(request: Request) -> str:
    return getattr(request.state, "trace_id", None) or request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"


def register_exception_handlers(app: FastAPI) -> None:
    """Attach RFC 7807 exception handlers to the FastAPI application."""

    @app.exception_handler(LegacyXError)
    async def legacyx_error_handler(request: Request, exc: LegacyXError) -> JSONResponse:
        trace_id = _trace_id_from_request(request)
        problem = ProblemDetail(
            type=exc.error_type,
            title=exc.title,
            status=exc.status_code,
            detail=exc.detail,
            instance=str(request.url.path),
            error_code=exc.error_code,
            trace_id=trace_id,
            extensions=exc.extra,
        )
        return JSONResponse(status_code=exc.status_code, content=problem.model_dump(exclude_none=True))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        trace_id = _trace_id_from_request(request)
        sanitized_errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": str(err.get("msg", "Invalid value")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        problem = ProblemDetail(
            type="https://legacyx.dev/errors/validation-error",
            title="Request Validation Failed",
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more request parameters failed schema validation.",
            instance=str(request.url.path),
            error_code="VALIDATION_ERROR",
            trace_id=trace_id,
            extensions={"errors": sanitized_errors},
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=problem.model_dump(exclude_none=True),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        trace_id = _trace_id_from_request(request)
        problem = ProblemDetail(
            type="https://legacyx.dev/errors/http-error",
            title=f"HTTP {exc.status_code}",
            status=exc.status_code,
            detail=str(exc.detail),
            instance=str(request.url.path),
            error_code=f"HTTP_{exc.status_code}",
            trace_id=trace_id,
        )
        return JSONResponse(status_code=exc.status_code, content=problem.model_dump(exclude_none=True))

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        trace_id = _trace_id_from_request(request)
        logger.exception("Unhandled server exception", extra={"trace_id": trace_id})
        problem = ProblemDetail(
            type="https://legacyx.dev/errors/internal-error",
            title="Internal Server Error",
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected internal error occurred. Reference the trace_id for diagnostics.",
            instance=str(request.url.path),
            error_code="INTERNAL_SERVER_ERROR",
            trace_id=trace_id,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=problem.model_dump(exclude_none=True),
        )
