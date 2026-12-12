"""End-to-End M5 Equivalence Verification Orchestrator."""

from __future__ import annotations

import uuid
from pathlib import Path

from pydantic import BaseModel, Field

from app.agents.llm_provider import LLMProvider, NoOpLLMProvider
from app.agents.migration_planner import MigrationPlan
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.business_rules.schemas import BusinessRuleSchema
from app.equivalence.comparator import SemanticComparisonEngine, TestComparisonVerdict
from app.equivalence.diagnosis import FailureDiagnosisEngine, FailureDiagnosisReport
from app.equivalence.input_normalizer import InputNormalizationService, NormalizedInputPackage
from app.equivalence.output_normalizer import NormalizationPolicy
from app.equivalence.preflight import EnvironmentCapabilityReport, EnvironmentPreflightService
from app.equivalence.regression import RegressionPlanSummary, RegressionTestManager
from app.equivalence.report import EquivalenceReportDocument, EquivalenceReportGenerator
from app.equivalence.runners import (
    CobolExecutionAdapter,
    JavaExecutionAdapter,
    SandboxExecutionResult,
)
from app.migration.ir import MigrationIR
from app.migration.java_generator import MigrationTraceabilityEntry
from app.testing.generator import GeneratedTestCase, GeneratedTestSuite, TestCaseGenerator


class VerificationPipelineResult(BaseModel):
    """Complete structured output from a single versioned verification run."""

    verification_id: str
    test_suite_id: str
    preflight: EnvironmentCapabilityReport
    suite: GeneratedTestSuite
    executed_cases: list[GeneratedTestCase] = Field(default_factory=list)
    normalized_inputs: list[NormalizedInputPackage] = Field(default_factory=list)
    cobol_executions: list[SandboxExecutionResult] = Field(default_factory=list)
    java_executions: list[SandboxExecutionResult] = Field(default_factory=list)
    verdicts: list[TestComparisonVerdict] = Field(default_factory=list)
    diagnoses: list[FailureDiagnosisReport] = Field(default_factory=list)
    regression_plan: RegressionPlanSummary
    report: EquivalenceReportDocument


def run_verification_pipeline(
    *,
    verification_id: uuid.UUID,
    test_suite_id: uuid.UUID,
    project_id: uuid.UUID,
    migration_id: uuid.UUID,
    version_tag: str,
    source_root: Path,
    generated_project_dir: Path,
    analysis_bundle: ProjectAnalysisBundle,
    migration_ir: MigrationIR,
    plan: MigrationPlan,
    rules: list[BusinessRuleSchema],
    migration_traceability: list[MigrationTraceabilityEntry],
    generated_hashes: dict[str, str],
    normalization_policy: NormalizationPolicy | None = None,
    llm_provider: LLMProvider | None = None,
    enable_ai_tests: bool = False,
    enable_ai_diagnosis: bool = True,
    cobol_runner: CobolExecutionAdapter | None = None,
    java_runner: JavaExecutionAdapter | None = None,
    preflight_report: EnvironmentCapabilityReport | None = None,
    existing_cases: list[GeneratedTestCase] | None = None,
    previous_verification_id: str | None = None,
    previous_outcomes_by_test_id: dict[str, str] | None = None,
    only_failed_and_boundary: bool = False,
) -> VerificationPipelineResult:
    """Execute preflight, test generation/selection, isolated COBOL+Java runs, semantic comparison & diagnosis."""
    preflight = preflight_report or EnvironmentPreflightService().probe()
    llm = llm_provider or NoOpLLMProvider()
    policy = normalization_policy or NormalizationPolicy()

    if existing_cases is not None:
        all_cases = [c.model_copy(deep=True) for c in existing_cases]
        suite = GeneratedTestSuite(
            suite_name=f"Regression Suite ({len(all_cases)} vectors)",
            migration_id=str(migration_id),
            project_id=str(project_id),
            cases=all_cases,
            covered_categories=sorted({c.category for c in all_cases}),
            covered_rule_ids=sorted({rid for c in all_cases for rid in c.related_rule_ids}),
            uncovered_rule_ids=[],
        )
    else:
        suite = TestCaseGenerator().generate_suite(
            migration_id=str(migration_id),
            project_id=str(project_id),
            migration_ir=migration_ir,
            rules=rules,
            llm_provider=llm,
            enable_ai=enable_ai_tests,
        )

    reg_plan, selected_cases = RegressionTestManager().plan_regression(
        migration_run_id=str(migration_id),
        current_cases=suite.cases,
        previous_verification_id=previous_verification_id,
        previous_outcomes_by_test_id=previous_outcomes_by_test_id,
        only_failed_and_boundary=only_failed_and_boundary,
    )

    c_adapter = cobol_runner or CobolExecutionAdapter()
    j_adapter = java_runner or JavaExecutionAdapter()
    in_norm = InputNormalizationService()
    comparator = SemanticComparisonEngine()
    diag_engine = FailureDiagnosisEngine()

    unit_by_prog = {u.program_id: u for u in migration_ir.units}
    plan_by_prog = {u.program_id: u for u in plan.units}
    file_fmt_by_path = {u.source_filename: u.source_format for u in migration_ir.units}
    cb_dirs: set[str] = {"."}
    for rpt in analysis_bundle.copybook_reports.values():
        for cp in getattr(rpt, "resolved_copybooks", []):
            cp_dir = str(Path(str(cp)).parent).replace("\\", "/")
            cb_dirs.add("." if cp_dir in ("", ".") else cp_dir)
    copybook_dirs = sorted(cb_dirs)

    normalized_inputs: list[NormalizedInputPackage] = []
    cobol_runs: list[SandboxExecutionResult] = []
    java_runs: list[SandboxExecutionResult] = []
    verdicts: list[TestComparisonVerdict] = []
    diagnoses: list[FailureDiagnosisReport] = []

    for tc in selected_cases:
        unit = unit_by_prog.get(tc.program_id)
        planned = plan_by_prog.get(tc.program_id)
        norm_pkg = in_norm.normalize(test_case=tc, unit=unit)
        normalized_inputs.append(norm_pkg)

        entry_file = unit.source_filename if unit else f"{tc.program_id}.cbl"
        src_fmt = file_fmt_by_path.get(entry_file, "FIXED")

        c_res = c_adapter.execute_case(
            source_root=source_root,
            entry_cobol_file=entry_file,
            copybook_dirs=copybook_dirs,
            source_format=src_fmt,
            unit=unit,
            normalized_input=norm_pkg,
        )
        if planned is not None and unit is not None:
            j_res = j_adapter.execute_case(
                generated_project_dir=generated_project_dir,
                unit=unit,
                planned=planned,
                normalized_input=norm_pkg,
            )
        else:
            j_res = SandboxExecutionResult(
                runtime_target="JAVA",
                test_id=tc.test_id,
                program_id=tc.program_id,
                status="COMPILATION_FAILED",
                executed_in_sandbox=False,
                docker_image=j_adapter.docker_image,
                detail=f"Missing Java migration unit plan for program '{tc.program_id}'.",
            )

        cobol_runs.append(c_res)
        java_runs.append(j_res)

        verdict = comparator.compare(
            cobol_exec=c_res,
            java_exec=j_res,
            policy=policy,
            expected_error_or_overflow=tc.expected_error_or_overflow,
        )
        verdicts.append(verdict)
        tc.execution_status = verdict.outcome

        if verdict.outcome != "EQUIVALENT":
            diag = diag_engine.diagnose(
                test_case=tc,
                verdict=verdict,
                traceability=migration_traceability,
                llm_provider=llm if enable_ai_diagnosis else NoOpLLMProvider(),
            )
            if diag is not None:
                diagnoses.append(diag)

    report = EquivalenceReportGenerator().build_report(
        verification_id=str(verification_id),
        project_id=str(project_id),
        migration_id=str(migration_id),
        version_tag=version_tag,
        analysis_bundle=analysis_bundle,
        migration_ir=migration_ir,
        generated_hashes=generated_hashes,
        test_suite_id=str(test_suite_id),
        suite=suite,
        cases=selected_cases,
        cobol_runs=cobol_runs,
        java_runs=java_runs,
        verdicts=verdicts,
        diagnoses=diagnoses,
        migration_traceability=migration_traceability,
        preflight=preflight,
    )

    return VerificationPipelineResult(
        verification_id=str(verification_id),
        test_suite_id=str(test_suite_id),
        preflight=preflight,
        suite=suite,
        executed_cases=selected_cases,
        normalized_inputs=normalized_inputs,
        cobol_executions=cobol_runs,
        java_executions=java_runs,
        verdicts=verdicts,
        diagnoses=diagnoses,
        regression_plan=reg_plan,
        report=report,
    )
