"""FastAPI application factory and lifecycle configuration."""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, trace_id_var
from app.services.health_service import check_storage_health, get_health_status
from app.db.migration_check import check_schema_migration_status

logger = logging.getLogger("legacyx.app")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings: Settings = app.state.settings
    health = get_health_status(settings)
    schema = check_schema_migration_status(settings)
    storage = check_storage_health(settings)
    logger.info(
        "Starting %s v%s (env=%s db=%s schema=%s storage_writable=%s llm_configured=%s)",
        settings.app_name,
        settings.app_version,
        settings.app_env,
        health.database.status,
        schema.status,
        storage.writable,
        settings.is_llm_configured,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the LEGACYX FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level, secrets=cfg.runtime_secrets())

    app = FastAPI(
        title=f"{cfg.app_name} API",
        version=cfg.app_version,
        description="Enterprise Hybrid Deterministic + AI COBOL-to-Java Modernization Platform",
        openapi_url=f"{cfg.api_v1_prefix}/openapi.json",
        docs_url=f"{cfg.api_v1_prefix}/docs",
        redoc_url=f"{cfg.api_v1_prefix}/redoc",
        lifespan=lifespan,
    )
    app.state.settings = cfg

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_trace_id(request: Request, call_next):
        trace_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        request.state.trace_id = trace_id
        token = trace_id_var.set(trace_id)
        try:
            response = await call_next(request)
        finally:
            trace_id_var.reset(token)
        response.headers["X-Request-ID"] = trace_id
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=cfg.api_v1_prefix)

    return app


app = create_app()
