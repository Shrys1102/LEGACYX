"""Persistent Regression Test Manager (Phase 10)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.testing.generator import GeneratedTestCase


class RegressionPlanSummary(BaseModel):
    """Tracks previously passing, previously failing, and boundary suites for re-verification."""

    migration_run_id: str
    previous_verification_id: str | None = None
    recompilation_required: bool = True
    previously_passing_ids: list[str] = Field(default_factory=list)
    previously_failing_ids: list[str] = Field(default_factory=list)
    boundary_test_ids: list[str] = Field(default_factory=list)
    total_selected_cases: int = 0
    ordered_test_ids: list[str] = Field(default_factory=list)


class RegressionTestManager:
    """Builds ordered regression re-run plans preserving prior failure/passing history."""

    def plan_regression(
        self,
        *,
        migration_run_id: str,
        current_cases: list[GeneratedTestCase],
        previous_verification_id: str | None = None,
        previous_outcomes_by_test_id: dict[str, str] | None = None,
        only_failed_and_boundary: bool = False,
    ) -> tuple[RegressionPlanSummary, list[GeneratedTestCase]]:
        prev = previous_outcomes_by_test_id or {}
        prev_fail: list[GeneratedTestCase] = []
        boundary: list[GeneratedTestCase] = []
        prev_pass: list[GeneratedTestCase] = []
        remaining: list[GeneratedTestCase] = []

        for tc in current_cases:
            prior = prev.get(tc.test_id)
            if prior == "NOT_EQUIVALENT":
                prev_fail.append(tc)
            elif tc.category in ("BOUNDARY", "DECIMAL_PRECISION", "OVERFLOW", "LOOP_BOUNDARY"):
                boundary.append(tc)
            elif prior == "EQUIVALENT":
                prev_pass.append(tc)
            else:
                remaining.append(tc)

        if only_failed_and_boundary and (prev_fail or boundary):
            selected = [*prev_fail, *boundary]
        else:
            # Execute failing regression tests first, then boundaries, then previously passing, then new vectors
            selected = [*prev_fail, *boundary, *prev_pass, *remaining]

        summary = RegressionPlanSummary(
            migration_run_id=migration_run_id,
            previous_verification_id=previous_verification_id,
            recompilation_required=True,
            previously_passing_ids=[t.test_id for t in prev_pass],
            previously_failing_ids=[t.test_id for t in prev_fail],
            boundary_test_ids=[t.test_id for t in boundary],
            total_selected_cases=len(selected),
            ordered_test_ids=[t.test_id for t in selected],
        )
        return summary, selected
