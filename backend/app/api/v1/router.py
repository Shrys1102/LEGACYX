"""Aggregated v1 API router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints import analysis, audit, auth, dependencies, health, migrations, projects, repairs, rules, sources, system, verifications

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(audit.router)
api_router.include_router(projects.router)
api_router.include_router(sources.router)
api_router.include_router(analysis.router)
api_router.include_router(rules.router)
api_router.include_router(migrations.router)
api_router.include_router(verifications.router)
api_router.include_router(repairs.router)
api_router.include_router(dependencies.router)
