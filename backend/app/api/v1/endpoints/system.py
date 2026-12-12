"""System capability and environment status endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.config import Settings
from app.schemas.system import SystemInfoResponse
from app.services.system_info_service import get_system_info

router = APIRouter(tags=["system"])


@router.get(
    "/system/info",
    response_model=SystemInfoResponse,
    summary="System Capabilities & Environment Introspection",
    description="Reports real module readiness, local toolchain availability, storage boundaries, and non-secret AI provider configuration.",
)
def system_info(request: Request) -> SystemInfoResponse:
    settings: Settings = request.app.state.settings
    return get_system_info(settings)
