"""Unit tests for Pydantic schema validation contracts."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.common import ProblemDetail
from app.schemas.system import DatabaseHealth, HealthResponse


def test_health_response_validates_strict_status_literals() -> None:
    valid = HealthResponse(
        status="ok",
        service="LEGACYX",
        version="0.1.0",
        environment="test",
        timestamp=datetime.now(timezone.utc),
        database=DatabaseHealth(
            status="not_configured",
            configured=False,
            detail="DATABASE_URL not set.",
        ),
    )
    assert valid.database.configured is False

    with pytest.raises(ValidationError):
        HealthResponse(
            status="healthy_ish",  # type: ignore[arg-type]
            service="LEGACYX",
            version="0.1.0",
            environment="test",
            timestamp=datetime.now(timezone.utc),
            database=DatabaseHealth(status="connected", configured=True, detail="ok"),
        )


def test_problem_detail_contract() -> None:
    problem = ProblemDetail(
        type="https://legacyx.dev/errors/test",
        title="Test Error",
        status=400,
        detail="Invalid input.",
        instance="/api/v1/test",
        error_code="TEST_ERROR",
        trace_id="req_123",
    )
    assert problem.status == 400
    assert problem.extensions == {}
