"""FastAPI endpoints for M5 Functional Equivalence Verification & Regression Runs."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.llm_provider import build_llm_provider
from app.agents.migration_planner import MigrationPlan
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.audit.ledger import record_audit_event
from app.auth.rbac import AuthenticatedActor, require_permission
from app.business_rules.schemas import BusinessRuleSchema
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.db.session import get_db
from app.equivalence.comparator import ComparisonItem
from app.equivalence.orchestrator import VerificationPipelineResult, run_verification_pipeline
from app.equivalence.output_normalizer import NormalizationPolicy
from app.equivalence.preflight import EnvironmentCapabilityReport, EnvironmentPreflightService
from app.equivalence.regression import RegressionPlanSummary
from app.equivalence.report import EquivalenceReportDocument
from app.equivalence.runners import CobolExecutionAdapter, JavaExecutionAdapter
from app.migration.ir import MigrationIR
from app.migration.java_generator import MigrationTraceabilityEntry
from app.models.entities import (
    AnalysisResult,
    AuditEvent,
    BusinessRule,
    ComparisonResult,
    ExecutionArtifact,
    FailureDiagnosis,
    GeneratedArtifact,
    MigrationRun,
    MigrationTraceabilityRecord,
    Project,
    RegressionRun,
    TestCaseRecord,
    TestExecution,
    TestSuite,
    VerificationReport,
    VerificationRun,
)
from app.schemas.verification import (
    MigrationVerificationListResponse,
    VerificationComparisonResponse,
    VerificationComparisonsPageResponse,
    VerificationDetailResponse,
    VerificationFailureItemResponse,
    VerificationFailuresPageResponse,
    VerificationRerunRequest,
    VerificationSummaryResponse,
    VerificationTestItemResponse,
    VerificationTestsPageResponse,
    VerificationTriggerRequest,
)
from app.testing.generator import GeneratedTestCase

router = APIRouter(tags=["verification"])


def _require_migration(migration_id: uuid.UUID, db: Session) -> MigrationRun:
    run = db.get(MigrationRun, migration_id)
    if run is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MIGRATION_NOT_FOUND",
            title="Migration Not Found",
            detail=f"Migration '{migration_id}' does not exist.",
        )
    return run


def _require_verification(verification_id: uuid.UUID, db: Session) -> VerificationRun:
    vrun = db.get(VerificationRun, verification_id)
    if vrun is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="VERIFICATION_NOT_FOUND",
            title="Verification Run Not Found",
            detail=f"Verification run '{verification_id}' does not exist.",
        )
    return vrun


def _to_summary(row: VerificationRun) -> VerificationSummaryResponse:
    return VerificationSummaryResponse(
        verification_id=row.id,
        project_id=row.project_id,
        migration_id=row.migration_run_id,
        test_suite_id=row.test_suite_id,
        version_number=row.version_number,
        run_status=row.run_status,
        verdict=row.verdict,
        claim_scope=row.claim_scope,
        total_cases=row.total_cases,
        cases_executed=row.cases_executed,
        passed_cases=row.passed_cases,
        failed_cases=row.failed_cases,
        inconclusive_cases=row.inconclusive_cases,
        match_percentage=row.match_percentage,
        business_rule_coverage_pct=row.business_rule_coverage_pct,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _execute_and_persist_verification(
    *,
    migration: MigrationRun,
    request: Request,
    db: Session,
    policy: NormalizationPolicy,
    enable_ai_tests: bool,
    enable_ai_diagnosis: bool,
    existing_cases: list[GeneratedTestCase] | None = None,
    previous_verification_id: uuid.UUID | None = None,
    previous_outcomes: dict[str, str] | None = None,
    only_failed_and_boundary: bool = False,
    trigger_reason: str = "INITIAL_VERIFICATION",
    actor: AuthenticatedActor | None = None,
) -> VerificationDetailResponse:
    project = db.get(Project, migration.project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{migration.project_id}' does not exist.",
        )

    analysis_row = (
        db.get(AnalysisResult, migration.analysis_result_id)
        if migration.analysis_result_id
        else db.scalar(
            select(AnalysisResult)
            .where(AnalysisResult.project_id == migration.project_id)
            .order_by(AnalysisResult.created_at.desc())
        )
    )
    if analysis_row is None:
        raise LegacyXError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ANALYSIS_REQUIRED",
            title="Analysis Required",
            detail="Project COBOL analysis is required prior to running verification.",
        )

    analysis_bundle = ProjectAnalysisBundle.model_validate(analysis_row.ir_payload)
    migration_ir = MigrationIR.model_validate(migration.migration_ir_payload)
    plan = MigrationPlan.model_validate(migration.plan_payload)
    rule_rows = list(db.scalars(select(BusinessRule).where(BusinessRule.project_id == migration.project_id)).all())
    rules = [BusinessRuleSchema.model_validate(r.rule_payload) for r in rule_rows if r.rule_payload]

    trace_rows = list(
        db.scalars(
            select(MigrationTraceabilityRecord).where(MigrationTraceabilityRecord.migration_run_id == migration.id)
        ).all()
    )
    traceability = [
        MigrationTraceabilityEntry(
            trace_id=f"TRC-{idx + 1:05d}",
            program_id=t.program_id,
            generated_file=t.generated_file,
            target_class=t.target_class,
            target_method=t.target_method,
            target_start_line=t.target_start_line,
            target_end_line=t.target_end_line,
            original_file=t.original_file,
            original_start_line=t.original_start_line,
            original_end_line=t.original_end_line,
            ir_node_id=t.ir_node_id,
            business_rule_ids=t.business_rule_ids,
            transformation_method=t.transformation_method,
            validation_status=t.validation_status,
        )
        for idx, t in enumerate(trace_rows)
    ]

    art_rows = list(
        db.scalars(select(GeneratedArtifact).where(GeneratedArtifact.migration_run_id == migration.id)).all()
    )
    generated_hashes = {a.relative_path: a.sha256 for a in art_rows}

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    llm_provider = getattr(request.app.state, "llm_provider_override", None) or build_llm_provider(settings)
    cobol_runner = getattr(request.app.state, "cobol_runner_override", None) or CobolExecutionAdapter(
        docker_image=settings.docker_cobol_image,
        timeout_seconds=settings.sandbox_timeout_seconds,
    )
    java_runner = getattr(request.app.state, "java_runner_override", None) or JavaExecutionAdapter(
        docker_image=settings.docker_java_image,
        timeout_seconds=settings.sandbox_timeout_seconds,
    )
    preflight_override = getattr(request.app.state, "preflight_report_override", None)

    next_ver = (
        db.scalar(
            select(func.max(VerificationRun.version_number)).where(
                VerificationRun.migration_run_id == migration.id
            )
        )
        or 0
    ) + 1

    verification_id = uuid.uuid4()
    test_suite_id = uuid.uuid4()
    raw_candidate = settings.upload_storage_dir / str(project.id) / "raw"
    source_root = raw_candidate if raw_candidate.is_dir() else (settings.upload_storage_dir / str(project.id))
    generated_dir = Path(migration.output_dir)

    result: VerificationPipelineResult = run_verification_pipeline(
        verification_id=verification_id,
        test_suite_id=test_suite_id,
        project_id=project.id,
        migration_id=migration.id,
        version_tag=migration.version_tag,
        source_root=source_root,
        generated_project_dir=generated_dir,
        analysis_bundle=analysis_bundle,
        migration_ir=migration_ir,
        plan=plan,
        rules=rules,
        migration_traceability=traceability,
        generated_hashes=generated_hashes,
        normalization_policy=policy,
        llm_provider=llm_provider,
        enable_ai_tests=enable_ai_tests,
        enable_ai_diagnosis=enable_ai_diagnosis,
        cobol_runner=cobol_runner,
        java_runner=java_runner,
        preflight_report=preflight_override,
        existing_cases=existing_cases,
        previous_verification_id=str(previous_verification_id) if previous_verification_id else None,
        previous_outcomes_by_test_id=previous_outcomes,
        only_failed_and_boundary=only_failed_and_boundary,
    )

    suite_row = TestSuite(
        id=test_suite_id,
        project_id=project.id,
        migration_run_id=migration.id,
        name=result.suite.suite_name,
        suite_version=next_ver,
        generation_mode="HYBRID_AI" if enable_ai_tests and result.suite.ai_suggestions_count > 0 else "DETERMINISTIC",
        case_count=len(result.executed_cases),
        vectors_payload=[c.model_dump(mode="json") for c in result.executed_cases],
    )
    db.add(suite_row)
    db.flush()

    tc_id_by_code: dict[str, uuid.UUID] = {}
    for tc in result.executed_cases:
        tc_row = TestCaseRecord(
            test_suite_id=suite_row.id,
            test_code=tc.test_id,
            program_id=tc.program_id,
            title=tc.title,
            category=tc.category,
            generation_method=tc.generation_method,
            is_intentionally_invalid=tc.is_intentionally_invalid,
            expected_error_or_overflow=tc.expected_error_or_overflow,
            expected_behavior=tc.expected_behavior,
            input_values=tc.input_values,
            stdin_lines=tc.stdin_lines,
            file_inputs=tc.file_inputs,
            related_rule_ids=tc.related_rule_ids,
            source_references=tc.source_references,
            execution_status=tc.execution_status,
        )
        db.add(tc_row)
        db.flush()
        tc_id_by_code[tc.test_id] = tc_row.id

    vrun_row = VerificationRun(
        id=verification_id,
        project_id=project.id,
        migration_run_id=migration.id,
        test_suite_id=suite_row.id,
        version_number=next_ver,
        run_status=result.report.run_status,
        verdict=result.report.verdict,
        claim_scope=result.report.claim_scope,
        total_cases=result.report.total_cases,
        cases_executed=result.report.cases_executed,
        passed_cases=result.report.passed_cases,
        failed_cases=result.report.failed_cases,
        inconclusive_cases=result.report.inconclusive_cases,
        match_percentage=result.report.match_percentage,
        business_rule_coverage_pct=result.report.business_rule_coverage_pct,
        preflight_payload=result.preflight.model_dump(mode="json"),
        normalization_policy=policy.model_dump(mode="json"),
        report_payload=result.report.model_dump(mode="json"),
    )
    db.add(vrun_row)
    db.flush()

    for exec_res in (*result.cobol_executions, *result.java_executions):
        tc_id = tc_id_by_code.get(exec_res.test_id)
        ex_row = TestExecution(
            test_suite_id=suite_row.id,
            verification_run_id=vrun_row.id,
            test_case_id=tc_id,
            test_code=exec_res.test_id,
            runtime_target=exec_res.runtime_target,
            status=exec_res.status,
            compiler_version=exec_res.compiler_version,
            runtime_version=exec_res.runtime_version,
            exit_code=exec_res.exit_code,
            passed_cases=1 if exec_res.status == "COMPLETED" else 0,
            failed_cases=1 if exec_res.status in ("COMPILATION_FAILED", "EXECUTION_FAILED", "TIMEOUT") else 0,
            duration_ms=exec_res.duration_ms,
            raw_stdout=exec_res.raw_stdout,
            raw_stderr=exec_res.raw_stderr,
            input_representation=exec_res.input_representation,
            results_payload=exec_res.model_dump(mode="json"),
        )
        db.add(ex_row)
        db.flush()

        for fname, fcontent in exec_res.output_files.items():
            db.add(
                ExecutionArtifact(
                    verification_run_id=vrun_row.id,
                    test_execution_id=ex_row.id,
                    runtime_target=exec_res.runtime_target,
                    artifact_name=fname,
                    artifact_type="OUTPUT_FILE",
                    sha256=hashlib.sha256(fcontent.encode("utf-8")).hexdigest(),
                    content_preview=fcontent[:4000],
                )
            )

    for v in result.verdicts:
        db.add(
            ComparisonResult(
                verification_run_id=vrun_row.id,
                test_case_id=tc_id_by_code.get(v.test_id),
                test_code=v.test_id,
                program_id=v.program_id,
                outcome=v.outcome,
                inconclusive_reason=v.inconclusive_reason,
                mismatch_categories=v.mismatch_categories,
                comparisons_payload=[c.model_dump(mode="json") for c in v.comparisons],
                cobol_captured=v.cobol_captured.model_dump(mode="json") if v.cobol_captured else None,
                java_captured=v.java_captured.model_dump(mode="json") if v.java_captured else None,
                summary=v.summary,
            )
        )

    for diag in result.diagnoses:
        db.add(
            FailureDiagnosis(
                verification_run_id=vrun_row.id,
                test_code=diag.test_id,
                program_id=diag.program_id,
                likely_category=diag.likely_category,
                confidence=diag.confidence,
                root_cause_hypothesis=diag.root_cause_hypothesis,
                evidence_summary=diag.evidence_summary,
                is_hypothesis=diag.is_hypothesis,
                auto_applied=diag.auto_applied,
                generation_mode=diag.generation_mode,
                cobol_source_refs=diag.cobol_source_refs,
                java_traceability_refs=diag.java_traceability_refs,
                related_rule_ids=diag.related_rule_ids,
                suggested_review_action=diag.suggested_review_action,
            )
        )

    db.add(
        VerificationReport(
            verification_run_id=vrun_row.id,
            project_id=project.id,
            migration_run_id=migration.id,
            report_version=result.report.report_version,
            verdict=result.report.verdict,
            claim_scope=result.report.claim_scope,
            match_percentage=result.report.match_percentage,
            report_payload=result.report.model_dump(mode="json"),
        )
    )
    db.add(
        RegressionRun(
            verification_run_id=vrun_row.id,
            migration_run_id=migration.id,
            previous_verification_id=previous_verification_id,
            trigger_reason=trigger_reason,
            plan_payload=result.regression_plan.model_dump(mode="json"),
        )
    )

    # Synchronize migration.verification_status conservatively
    migration.verification_status = result.report.verdict
    record_audit_event(
        db,
        event_type="VERIFICATION_EXECUTED",
        entity_type="verification_run",
        entity_id=str(vrun_row.id),
        project_id=project.id,
        migration_id=migration.id,
        version_tag=migration.version_tag,
        actor_id=actor.user_id if actor else None,
        actor_role=actor.role if actor else None,
        payload={
            "migration_id": str(migration.id),
            "version_number": next_ver,
            "run_status": result.report.run_status,
            "verdict": result.report.verdict,
            "claim_scope": result.report.claim_scope,
            "passed_cases": result.report.passed_cases,
            "failed_cases": result.report.failed_cases,
            "inconclusive_cases": result.report.inconclusive_cases,
        },
    )
    db.commit()
    db.refresh(vrun_row)

    return VerificationDetailResponse(
        **_to_summary(vrun_row).model_dump(),
        preflight=result.preflight,
        normalization_policy=policy,
        report=result.report,
        regression_plan=result.regression_plan,
    )


@router.get(
    "/verifications/preflight",
    response_model=EnvironmentCapabilityReport,
    summary="Probe Host & Isolated Container Toolchain Readiness for M5",
)
def get_verification_preflight(request: Request) -> EnvironmentCapabilityReport:
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    override = getattr(request.app.state, "preflight_report_override", None)
    return override or EnvironmentPreflightService(settings=settings).probe()


@router.post(
    "/migrations/{migration_id}/verification",
    response_model=VerificationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate Tests & Execute Sandboxed Differential Equivalence Verification",
)
def trigger_verification(
    migration_id: uuid.UUID,
    request: Request,
    payload: VerificationTriggerRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("verification:run")),
    db: Session = Depends(get_db),
) -> VerificationDetailResponse:
    migration = _require_migration(migration_id, db)
    cfg = payload or VerificationTriggerRequest()
    return _execute_and_persist_verification(
        migration=migration,
        request=request,
        db=db,
        policy=cfg.normalization_policy,
        enable_ai_tests=cfg.enable_ai_tests,
        enable_ai_diagnosis=cfg.enable_ai_diagnosis,
        trigger_reason="INITIAL_VERIFICATION",
        actor=actor,
    )


@router.get(
    "/migrations/{migration_id}/verification",
    response_model=MigrationVerificationListResponse,
    summary="List Versioned Verification Runs & Latest Equivalence Report for a Migration",
)
def list_migration_verifications(
    migration_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> MigrationVerificationListResponse:
    _require_migration(migration_id, db)
    rows = list(
        db.scalars(
            select(VerificationRun)
            .where(VerificationRun.migration_run_id == migration_id)
            .order_by(VerificationRun.version_number.desc())
        ).all()
    )
    latest = (
        EquivalenceReportDocument.model_validate(rows[0].report_payload)
        if rows and rows[0].report_payload
        else None
    )
    return MigrationVerificationListResponse(
        migration_id=migration_id,
        runs=[_to_summary(r) for r in rows],
        latest_report=latest,
    )


@router.get(
    "/verifications/{verification_id}",
    response_model=VerificationDetailResponse,
    summary="Get Full Verification Run Details",
)
def get_verification_detail(
    verification_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> VerificationDetailResponse:
    vrun = _require_verification(verification_id, db)
    reg_row = db.scalar(
        select(RegressionRun).where(RegressionRun.verification_run_id == vrun.id)
    )
    return VerificationDetailResponse(
        **_to_summary(vrun).model_dump(),
        preflight=EnvironmentCapabilityReport.model_validate(vrun.preflight_payload),
        normalization_policy=NormalizationPolicy.model_validate(vrun.normalization_policy or {}),
        report=EquivalenceReportDocument.model_validate(vrun.report_payload),
        regression_plan=(
            RegressionPlanSummary.model_validate(reg_row.plan_payload) if reg_row and reg_row.plan_payload else None
        ),
    )


@router.get(
    "/verifications/{verification_id}/tests",
    response_model=VerificationTestsPageResponse,
    summary="List & Filter Generated Verification Test Cases",
)
def list_verification_tests(
    verification_id: uuid.UUID,
    outcome: str | None = Query(default=None),
    category: str | None = Query(default=None),
    program_id: str | None = Query(default=None),
    invalid_only: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> VerificationTestsPageResponse:
    vrun = _require_verification(verification_id, db)
    if not vrun.test_suite_id:
        return VerificationTestsPageResponse(verification_id=verification_id, total=0, offset=offset, limit=limit, items=[])

    q = select(TestCaseRecord).where(TestCaseRecord.test_suite_id == vrun.test_suite_id)
    if outcome:
        q = q.where(TestCaseRecord.execution_status == outcome.upper())
    if category:
        q = q.where(TestCaseRecord.category == category.upper())
    if program_id:
        q = q.where(TestCaseRecord.program_id == program_id.upper())
    if invalid_only:
        q = q.where(TestCaseRecord.is_intentionally_invalid.is_(True))

    rows = list(db.scalars(q.order_by(TestCaseRecord.test_code)).all())
    page = rows[offset : offset + limit]
    return VerificationTestsPageResponse(
        verification_id=verification_id,
        total=len(rows),
        offset=offset,
        limit=limit,
        items=[
            VerificationTestItemResponse(
                id=r.id,
                test_code=r.test_code,
                program_id=r.program_id,
                title=r.title,
                category=r.category,
                generation_method=r.generation_method,
                is_intentionally_invalid=r.is_intentionally_invalid,
                expected_error_or_overflow=r.expected_error_or_overflow,
                expected_behavior=r.expected_behavior,
                input_values=r.input_values,
                stdin_lines=r.stdin_lines,
                file_inputs=r.file_inputs,
                related_rule_ids=r.related_rule_ids,
                source_references=r.source_references,
                execution_status=r.execution_status,
            )
            for r in page
        ],
    )


@router.get(
    "/verifications/{verification_id}/comparisons",
    response_model=VerificationComparisonsPageResponse,
    summary="List COBOL vs Java Differential Output Comparisons",
)
def list_verification_comparisons(
    verification_id: uuid.UUID,
    outcome: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> VerificationComparisonsPageResponse:
    _require_verification(verification_id, db)
    q = select(ComparisonResult).where(ComparisonResult.verification_run_id == verification_id)
    if outcome:
        q = q.where(ComparisonResult.outcome == outcome.upper())
    rows = list(db.scalars(q.order_by(ComparisonResult.test_code)).all())
    page = rows[offset : offset + limit]
    return VerificationComparisonsPageResponse(
        verification_id=verification_id,
        total=len(rows),
        offset=offset,
        limit=limit,
        items=[
            VerificationComparisonResponse(
                id=r.id,
                test_code=r.test_code,
                program_id=r.program_id,
                outcome=r.outcome,
                inconclusive_reason=r.inconclusive_reason,
                mismatch_categories=r.mismatch_categories,
                comparisons=[ComparisonItem.model_validate(c) for c in r.comparisons_payload],
                cobol_captured=r.cobol_captured,
                java_captured=r.java_captured,
                summary=r.summary,
            )
            for r in page
        ],
    )


@router.get(
    "/verifications/{verification_id}/report",
    response_model=EquivalenceReportDocument,
    summary="Download/Inspect Complete Equivalence Verification Report",
)
def get_verification_report(
    verification_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> EquivalenceReportDocument:
    vrun = _require_verification(verification_id, db)
    return EquivalenceReportDocument.model_validate(vrun.report_payload)


@router.post(
    "/verifications/{verification_id}/rerun",
    response_model=VerificationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Re-run Regression Verification Suite (Preserves History as New Version)",
)
def rerun_verification(
    verification_id: uuid.UUID,
    request: Request,
    payload: VerificationRerunRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("verification:run")),
    db: Session = Depends(get_db),
) -> VerificationDetailResponse:
    prev_run = _require_verification(verification_id, db)
    migration = _require_migration(prev_run.migration_run_id, db)
    cfg = payload or VerificationRerunRequest()

    prev_tc_rows = (
        list(
            db.scalars(
                select(TestCaseRecord)
                .where(TestCaseRecord.test_suite_id == prev_run.test_suite_id)
                .order_by(TestCaseRecord.test_code)
            ).all()
        )
        if prev_run.test_suite_id
        else []
    )
    existing_cases = [
        GeneratedTestCase(
            test_id=r.test_code,
            program_id=r.program_id,
            title=r.title,
            category=r.category,  # type: ignore[arg-type]
            generation_method=r.generation_method,  # type: ignore[arg-type]
            input_values={str(k): str(v) for k, v in r.input_values.items()},
            stdin_lines=[str(x) for x in r.stdin_lines],
            file_inputs={str(k): str(v) for k, v in r.file_inputs.items()},
            is_intentionally_invalid=r.is_intentionally_invalid,
            expected_error_or_overflow=r.expected_error_or_overflow,
            expected_behavior=r.expected_behavior,
            related_rule_ids=r.related_rule_ids,
            source_references=r.source_references,
            execution_status="PENDING",
        )
        for r in prev_tc_rows
    ]
    prev_outcomes = {r.test_code: r.execution_status for r in prev_tc_rows}
    policy = cfg.normalization_policy or NormalizationPolicy.model_validate(prev_run.normalization_policy or {})

    return _execute_and_persist_verification(
        migration=migration,
        request=request,
        db=db,
        policy=policy,
        enable_ai_tests=False,
        enable_ai_diagnosis=cfg.enable_ai_diagnosis,
        existing_cases=existing_cases if existing_cases else None,
        previous_verification_id=prev_run.id,
        previous_outcomes=prev_outcomes,
        only_failed_and_boundary=cfg.only_failed_and_boundary,
        trigger_reason=cfg.trigger_reason,
        actor=actor,
    )


@router.get(
    "/verifications/{verification_id}/failures",
    response_model=VerificationFailuresPageResponse,
    summary="List Failure Root-Cause Hypotheses & Source Traceability Links",
)
def list_verification_failures(
    verification_id: uuid.UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> VerificationFailuresPageResponse:
    _require_verification(verification_id, db)
    rows = list(
        db.scalars(
            select(FailureDiagnosis)
            .where(FailureDiagnosis.verification_run_id == verification_id)
            .order_by(FailureDiagnosis.test_code)
        ).all()
    )
    page = rows[offset : offset + limit]
    return VerificationFailuresPageResponse(
        verification_id=verification_id,
        total=len(rows),
        offset=offset,
        limit=limit,
        items=[
            VerificationFailureItemResponse(
                id=r.id,
                test_code=r.test_code,
                program_id=r.program_id,
                likely_category=r.likely_category,
                confidence=r.confidence,
                root_cause_hypothesis=r.root_cause_hypothesis,
                evidence_summary=r.evidence_summary,
                is_hypothesis=r.is_hypothesis,
                auto_applied=r.auto_applied,
                generation_mode=r.generation_mode,
                cobol_source_refs=r.cobol_source_refs,
                java_traceability_refs=r.java_traceability_refs,
                related_rule_ids=r.related_rule_ids,
                suggested_review_action=r.suggested_review_action,
            )
            for r in page
        ],
    )
