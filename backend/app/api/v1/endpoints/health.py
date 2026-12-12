"""Health, liveness, and readiness probe endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.config import Settings
from app.schemas.system import HealthResponse, LivenessResponse, ReadinessResponse
from app.services.health_service import (
    get_health_status,
    get_liveness_status,
    get_readiness_status,
)

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Application & Database Health Check",
    description="Reports live backend health and real PostgreSQL connectivity without masking unconfigured or unreachable services.",
)
def health_check(request: Request) -> HealthResponse:
    settings: Settings = request.app.state.settings
    return get_health_status(settings)


@router.get(
    "/health/live",
    response_model=LivenessResponse,
    summary="Liveness Probe",
    description="Fast process liveness endpoint confirming the ASGI worker is responding.",
)
def liveness_check(request: Request) -> LivenessResponse:
    settings: Settings = request.app.state.settings
    return get_liveness_status(settings)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Production Readiness Probe",
    description="Strictly checks PostgreSQL connectivity, Alembic head schema validation, and writable storage directories. Returns HTTP 503 if not ready.",
)
def readiness_check(request: Request) -> ReadinessResponse | JSONResponse:
    settings: Settings = request.app.state.settings
    res = get_readiness_status(settings)
    if res.status != "ready":
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=res.model_dump(mode="json"),
        )
    return res
