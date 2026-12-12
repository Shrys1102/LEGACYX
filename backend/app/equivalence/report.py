"""Equivalence Report Generator & Verification Traceability Registry (Phase 11)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.equivalence.comparator import TestComparisonVerdict
from app.equivalence.diagnosis import FailureDiagnosisReport
from app.equivalence.preflight import EnvironmentCapabilityReport
from app.equivalence.runners import SandboxExecutionResult
from app.migration.ir import MigrationIR
from app.migration.java_generator import MigrationTraceabilityEntry
from app.testing.generator import GeneratedTestCase, GeneratedTestSuite

VerificationRunStatus = Literal[
    "TOOLING_UNAVAILABLE",
    "COMPILATION_FAILED",
    "EXECUTION_FAILED",
    "VERIFICATION_COMPLETED",
    "VERIFICATION_INCOMPLETE",
]

EquivalenceClaimScope = Literal[
    "FULL_APPLICATION_EQUIVALENCE",
    "SUPPORTED_SUBSET_EQUIVALENCE",
    "TEST_CASE_EQUIVALENCE",
    "NOT_EQUIVALENT",
    "INCONCLUSIVE",
    "TOOLING_UNAVAILABLE",
]


class VerificationTraceabilityLink(BaseModel):
    """Links test case execution evidence to Business Rules, COBOL lines, and Java lines."""

    test_id: str
    program_id: str
    outcome: str
    related_rule_ids: list[str] = Field(default_factory=list)
    cobol_source_refs: list[str] = Field(default_factory=list)
    java_target_refs: list[dict[str, Any]] = Field(default_factory=list)


class EquivalenceReportDocument(BaseModel):
    """Comprehensive audit-grade M5 verification report — never exaggerates equivalence."""

    report_version: str = "1.0.0"
    verification_id: str
    project_id: str
    migration_id: str
    version_tag: str
    generated_at: datetime
    run_status: VerificationRunStatus
    verdict: Literal["VERIFIED_EQUIVALENT", "PASSED_WITH_COVERAGE_GAPS", "FAILED_EQUIVALENCE", "INCONCLUSIVE", "TOOLING_UNAVAILABLE"]
    claim_scope: EquivalenceClaimScope
    claim_rationale: str

    source_hashes: dict[str, str] = Field(default_factory=dict)
    generated_artifact_hashes: dict[str, str] = Field(default_factory=dict)
    compiler_versions: dict[str, str | None] = Field(default_factory=dict)
    runtime_versions: dict[str, str | None] = Field(default_factory=dict)

    test_suite_id: str
    total_cases: int
    cases_executed: int
    eligible_completed_comparisons: int
    passed_cases: int
    failed_cases: int
    inconclusive_cases: int
    compilation_failures: int
    execution_failures: int
    match_percentage: float | None = None

    business_rule_coverage_pct: float = 0.0
    covered_rule_ids: list[str] = Field(default_factory=list)
    uncovered_rule_ids: list[str] = Field(default_factory=list)
    untested_areas: list[str] = Field(default_factory=list)

    decimal_comparisons_total: int = 0
    decimal_comparisons_passed: int = 0
    failure_explanations: list[FailureDiagnosisReport] = Field(default_factory=list)
    traceability_links: list[VerificationTraceabilityLink] = Field(default_factory=list)
    tooling_report: EnvironmentCapabilityReport | None = None


class EquivalenceReportGenerator:
    """Builds conservative, mathematically accurate equivalence reports and traceability links."""

    def build_report(
        self,
        *,
        verification_id: str,
        project_id: str,
        migration_id: str,
        version_tag: str,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR,
        generated_hashes: dict[str, str],
        test_suite_id: str,
        suite: GeneratedTestSuite,
        cases: list[GeneratedTestCase],
        cobol_runs: list[SandboxExecutionResult],
        java_runs: list[SandboxExecutionResult],
        verdicts: list[TestComparisonVerdict],
        diagnoses: list[FailureDiagnosisReport],
        migration_traceability: list[MigrationTraceabilityEntry],
        preflight: EnvironmentCapabilityReport,
    ) -> EquivalenceReportDocument:
        source_hashes = {u.source_filename: u.source_sha256 for u in migration_ir.units}

        c_comp_ver = next((r.compiler_version for r in cobol_runs if r.compiler_version), None)
        c_rt_ver = next((r.runtime_version for r in cobol_runs if r.runtime_version), None)
        j_comp_ver = next((r.compiler_version for r in java_runs if r.compiler_version), None)
        j_rt_ver = next((r.runtime_version for r in java_runs if r.runtime_version), None)

        passed = sum(1 for v in verdicts if v.outcome == "EQUIVALENT")
        failed = sum(1 for v in verdicts if v.outcome == "NOT_EQUIVALENT")
        inconclusive = sum(1 for v in verdicts if v.outcome == "INCONCLUSIVE")

        comp_failures = sum(
            1
            for r in (*cobol_runs, *java_runs)
            if r.status == "COMPILATION_FAILED"
        )
        exec_failures = sum(
            1
            for r in (*cobol_runs, *java_runs)
            if r.status in ("EXECUTION_FAILED", "TIMEOUT")
        )
        executed = sum(
            1
            for c, j in zip(cobol_runs, java_runs)
            if c.status != "TOOLING_UNAVAILABLE" and j.status != "TOOLING_UNAVAILABLE"
        )

        # Eligible completed comparisons exclude compilation failures & tooling unavailability
        eligible = passed + failed
        match_pct = round((passed / eligible) * 100.0, 2) if eligible > 0 else None

        # Decimal comparison metrics (exact scale/value checks)
        dec_items = [
            item
            for v in verdicts
            for item in v.comparisons
            if item.comparison_type in ("KEY_VALUE_NUMERIC", "DECIMAL_SCALE")
        ]
        dec_total = len(dec_items)
        dec_passed = sum(1 for item in dec_items if item.passed)

        # Business rule coverage (only count passed differential verification runs!)
        passed_test_ids = {v.test_id for v in verdicts if v.outcome == "EQUIVALENT"}
        all_rule_codes = sorted({rb.rule_code for u in migration_ir.units for rb in u.business_rules})
        verified_rule_ids = sorted(
            {
                rid
                for tc in cases
                if tc.test_id in passed_test_ids
                for rid in tc.related_rule_ids
            }
        )
        uncovered_rule_ids = [r for r in all_rule_codes if r not in verified_rule_ids]
        rule_cov_pct = (
            round((len(verified_rule_ids) / len(all_rule_codes)) * 100.0, 2)
            if all_rule_codes
            else (100.0 if passed > 0 and failed == 0 and inconclusive == 0 else 0.0)
        )

        # Untested / unsupported areas explicitly tracked
        untested_areas: list[str] = []
        for u in migration_ir.units:
            if u.supportability_tier in ("PARTIAL_MIGRATION", "UNSUPPORTED", "SYNTAX_ERROR"):
                untested_areas.append(
                    f"{u.program_id}: supportability tier is {u.supportability_tier} (contains partial/unsupported constructs)."
                )
            for p in u.paragraphs:
                for st in p.statements:
                    if st.support_status.value in ("PARTIAL", "UNSUPPORTED"):
                        untested_areas.append(
                            f"{u.program_id} {st.verb} at {st.source_span.file}:{st.source_span.start_line}"
                        )
        for tr in migration_traceability:
            if tr.transformation_method == "UNSUPPORTED_STUB" or tr.validation_status == "REQUIRES_REVIEW":
                untested_areas.append(
                    f"{tr.program_id} ({tr.original_file}:{tr.original_start_line}) emitted {tr.transformation_method}; requires manual review."
                )
        for uc in uncovered_rule_ids:
            untested_areas.append(f"Rule {uc} was not covered by a passing differential execution.")
        untested_areas = list(dict.fromkeys(untested_areas))

        # Determine honest run status, verdict, and claim scope
        all_tooling_unavailable = len(cobol_runs) > 0 and all(
            c.status == "TOOLING_UNAVAILABLE" or j.status == "TOOLING_UNAVAILABLE"
            for c, j in zip(cobol_runs, java_runs)
        )
        if all_tooling_unavailable or (len(cases) > 0 and executed == 0 and comp_failures == 0):
            run_status: VerificationRunStatus = "TOOLING_UNAVAILABLE"
            verdict_val = "TOOLING_UNAVAILABLE"
            claim_scope: EquivalenceClaimScope = "TOOLING_UNAVAILABLE"
            rationale = (
                "No differential executions ran because isolated Docker/GnuCOBOL/Java sandbox tooling "
                "is unavailable on this host. Generated tests are saved but execution has not occurred."
            )
        elif comp_failures > 0 and eligible == 0:
            run_status = "COMPILATION_FAILED"
            verdict_val = "INCONCLUSIVE"
            claim_scope = "INCONCLUSIVE"
            rationale = (
                f"Compilation failed ({comp_failures} compile failure(s)) before any test could compare outputs; "
                "not counted as pass or business logic mismatch."
            )
        elif exec_failures > 0 and eligible == 0:
            run_status = "EXECUTION_FAILED"
            verdict_val = "INCONCLUSIVE"
            claim_scope = "INCONCLUSIVE"
            rationale = "All runtime attempts failed or timed out without comparable output."
        elif failed > 0:
            run_status = "VERIFICATION_COMPLETED" if inconclusive == 0 else "VERIFICATION_INCOMPLETE"
            verdict_val = "FAILED_EQUIVALENCE"
            claim_scope = "NOT_EQUIVALENT"
            rationale = (
                f"{failed} of {eligible} eligible differential test(s) diverged between COBOL and Java "
                f"({match_pct}% match)."
            )
        elif inconclusive > 0 or eligible == 0:
            run_status = "VERIFICATION_INCOMPLETE"
            verdict_val = "INCONCLUSIVE"
            claim_scope = "INCONCLUSIVE"
            rationale = f"{inconclusive} case(s) were inconclusive; full equivalence cannot be asserted."
        else:
            # failed == 0, eligible > 0, inconclusive == 0
            run_status = "VERIFICATION_COMPLETED"
            has_unsupported_units = any(
                u.supportability_tier in ("PARTIAL_MIGRATION", "UNSUPPORTED", "SYNTAX_ERROR")
                for u in migration_ir.units
            )
            has_unsupported_stubs = any(
                tr.transformation_method == "UNSUPPORTED_STUB" or tr.validation_status == "REQUIRES_REVIEW"
                for tr in migration_traceability
            )
            if has_unsupported_units or has_unsupported_stubs:
                verdict_val = "PASSED_WITH_COVERAGE_GAPS"
                claim_scope = "SUPPORTED_SUBSET_EQUIVALENCE"
                rationale = (
                    f"All {passed}/{eligible} executed cases matched identically, but partial/unsupported COBOL "
                    "constructs or conditions exist; equivalence holds only for the executed supported subset."
                )
            elif uncovered_rule_ids or passed < 3:
                verdict_val = "PASSED_WITH_COVERAGE_GAPS"
                claim_scope = "TEST_CASE_EQUIVALENCE"
                rationale = (
                    f"All {passed}/{eligible} executed cases matched ({rule_cov_pct}% rule coverage); "
                    "claim is scoped to tested vectors until remaining rules/paths are covered."
                )
            else:
                verdict_val = "VERIFIED_EQUIVALENT"
                claim_scope = "FULL_APPLICATION_EQUIVALENCE"
                rationale = (
                    f"All {passed}/{eligible} executed differential tests matched with 100% business-rule coverage "
                    "across supported programs (no unsupported constructs present)."
                )

        # Build traceability registry links
        traces_by_prog: dict[str, list[MigrationTraceabilityEntry]] = {}
        for tr in migration_traceability:
            traces_by_prog.setdefault(tr.program_id, []).append(tr)

        tr_links: list[VerificationTraceabilityLink] = []
        for tc, v in zip(cases, verdicts):
            prog_tr = traces_by_prog.get(tc.program_id, [])
            if tc.related_rule_ids:
                matched_tr = [t for t in prog_tr if any(r in t.business_rule_ids for r in tc.related_rule_ids)]
                if matched_tr:
                    prog_tr = matched_tr
            tr_links.append(
                VerificationTraceabilityLink(
                    test_id=tc.test_id,
                    program_id=tc.program_id,
                    outcome=v.outcome,
                    related_rule_ids=tc.related_rule_ids,
                    cobol_source_refs=tc.source_references,
                    java_target_refs=[
                        {
                            "trace_id": t.trace_id,
                            "generated_file": t.generated_file,
                            "target_method": t.target_method,
                            "target_lines": f"{t.target_start_line}-{t.target_end_line}",
                        }
                        for t in prog_tr[:4]
                    ],
                )
            )

        return EquivalenceReportDocument(
            verification_id=verification_id,
            project_id=project_id,
            migration_id=migration_id,
            version_tag=version_tag,
            generated_at=datetime.now(timezone.utc),
            run_status=run_status,
            verdict=verdict_val,
            claim_scope=claim_scope,
            claim_rationale=rationale,
            source_hashes=source_hashes,
            generated_artifact_hashes=generated_hashes,
            compiler_versions={"cobol": c_comp_ver, "java": j_comp_ver},
            runtime_versions={"cobol": c_rt_ver, "java": j_rt_ver},
            test_suite_id=test_suite_id,
            total_cases=len(cases),
            cases_executed=executed,
            eligible_completed_comparisons=eligible,
            passed_cases=passed,
            failed_cases=failed,
            inconclusive_cases=inconclusive,
            compilation_failures=comp_failures,
            execution_failures=exec_failures,
            match_percentage=match_pct,
            business_rule_coverage_pct=rule_cov_pct,
            covered_rule_ids=verified_rule_ids,
            uncovered_rule_ids=uncovered_rule_ids,
            untested_areas=untested_areas,
            decimal_comparisons_total=dec_total,
            decimal_comparisons_passed=dec_passed,
            failure_explanations=diagnoses,
            traceability_links=tr_links,
            tooling_report=preflight,
        )
