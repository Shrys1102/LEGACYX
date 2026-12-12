"""Correction Validation & Regression Comparison Orchestrator (M6 Phase 5)."""

from __future__ import annotations

from pydantic import BaseModel


class RegressionDeltaComparison(BaseModel):
    """Compares M5 verification metrics before and after applying a self-healing patch."""

    previous_verification_id: str
    new_verification_id: str
    previous_passed: int
    previous_failed: int
    previous_inconclusive: int
    new_passed: int
    new_failed: int
    new_inconclusive: int
    new_verdict: str
    new_run_status: str
    correction_verified: bool
    final_repair_status: str  # REGRESSION_PASSED | REGRESSION_FAILED | REGRESSION_PENDING
    summary: str


def evaluate_regression_delta(
    *,
    previous_verification_id: str,
    previous_passed: int,
    previous_failed: int,
    previous_inconclusive: int,
    new_verification_id: str,
    new_passed: int,
    new_failed: int,
    new_inconclusive: int,
    new_cases_executed: int,
    new_verdict: str,
    new_run_status: str,
) -> RegressionDeltaComparison:
    """Strictly validate correction success: never claim pass without actual differential execution."""
    if new_run_status == "TOOLING_UNAVAILABLE" or new_cases_executed == 0:
        return RegressionDeltaComparison(
            previous_verification_id=previous_verification_id,
            new_verification_id=new_verification_id,
            previous_passed=previous_passed,
            previous_failed=previous_failed,
            previous_inconclusive=previous_inconclusive,
            new_passed=new_passed,
            new_failed=new_failed,
            new_inconclusive=new_inconclusive,
            new_verdict=new_verdict,
            new_run_status=new_run_status,
            correction_verified=False,
            final_repair_status="REGRESSION_PENDING",
            summary=(
                "Patch compiled/validated on disk, but differential execution could not run "
                "(TOOLING_UNAVAILABLE). Verification remains pending."
            ),
        )

    if new_failed == 0 and new_inconclusive == 0 and new_passed > 0 and new_cases_executed > 0:
        return RegressionDeltaComparison(
            previous_verification_id=previous_verification_id,
            new_verification_id=new_verification_id,
            previous_passed=previous_passed,
            previous_failed=previous_failed,
            previous_inconclusive=previous_inconclusive,
            new_passed=new_passed,
            new_failed=new_failed,
            new_inconclusive=new_inconclusive,
            new_verdict=new_verdict,
            new_run_status=new_run_status,
            correction_verified=True,
            final_repair_status="REGRESSION_PASSED",
            summary=(
                f"Correction verified by differential execution: failures dropped from "
                f"{previous_failed} -> 0 ({new_passed}/{new_cases_executed} tests equivalent)."
            ),
        )

    return RegressionDeltaComparison(
        previous_verification_id=previous_verification_id,
        new_verification_id=new_verification_id,
        previous_passed=previous_passed,
        previous_failed=previous_failed,
        previous_inconclusive=previous_inconclusive,
        new_passed=new_passed,
        new_failed=new_failed,
        new_inconclusive=new_inconclusive,
        new_verdict=new_verdict,
        new_run_status=new_run_status,
        correction_verified=False,
        final_repair_status="REGRESSION_FAILED",
        summary=(
            f"Patch regression validation did not clear failures "
            f"(failed={new_failed}, inconclusive={new_inconclusive}, verdict={new_verdict})."
        ),
    )
