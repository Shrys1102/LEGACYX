"""Clean M5 <-> M6 verification runner bridge without circular router imports."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.equivalence.output_normalizer import NormalizationPolicy
from app.models.entities import MigrationRun


def execute_and_persist_verification_for_run(
    *,
    migration: MigrationRun,
    request: Request,
    db: Session,
    policy: NormalizationPolicy,
    enable_ai_tests: bool,
    enable_ai_diagnosis: bool,
    previous_verification_id: uuid.UUID | None = None,
    previous_outcomes: dict[str, str] | None = None,
    only_failed_and_boundary: bool = False,
    trigger_reason: str = "REPAIR_VALIDATION",
) -> Any:
    from app.api.v1.endpoints.verifications import _execute_and_persist_verification

    return _execute_and_persist_verification(
        migration=migration,
        request=request,
        db=db,
        policy=policy,
        enable_ai_tests=enable_ai_tests,
        enable_ai_diagnosis=enable_ai_diagnosis,
        previous_verification_id=previous_verification_id,
        previous_outcomes=previous_outcomes,
        only_failed_and_boundary=only_failed_and_boundary,
        trigger_reason=trigger_reason,
    )
