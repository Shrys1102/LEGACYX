"""FastAPI endpoints for M6 AI Self-Healing Diagnosis, Patch Proposal, Approval, Apply, Validation, and Rollback."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request, status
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
from app.equivalence.api_bridge import execute_and_persist_verification_for_run
from app.equivalence.output_normalizer import NormalizationPolicy
from app.migration.compiler import CompilationService
from app.migration.ir import MigrationIR
from app.migration.java_generator import MigrationTraceabilityEntry
from app.models.entities import (
    AnalysisResult,
    AuditEvent,
    BusinessRule,
    ComparisonResult,
    FailureDiagnosis,
    GeneratedArtifact,
    MigrationRun,
    MigrationTraceabilityRecord,
    RepairApproval,
    RepairExecution,
    RepairPatch,
    RepairProposal,
    RepairRegressionRun,
    TestCaseRecord,
    TestExecution,
    VerificationRun,
)
from app.repair.failure_analyzer import FailureAnalysisEngine, StructuredFailureAnalysis
from app.repair.orchestrator import RegressionDeltaComparison, evaluate_regression_delta
from app.repair.patch_service import SafePatchService
from app.repair.rca_agent import RootCauseAgent, RootCauseAnalysisOutput
from app.schemas.repair import (
    DiagnoseRequest,
    DiagnosisDetailResponse,
    ProposeFixRequest,
    RepairApprovalResponse,
    RepairDecisionRequest,
    RepairExecutionResponse,
    RepairPatchResponse,
    RepairProposalDetailResponse,
    RepairRegressionResponse,
)

router = APIRouter(tags=["self-healing"])


def _require_verification(verification_id: uuid.UUID, db: Session) -> VerificationRun:
    vrun = db.get(VerificationRun, verification_id)
    if vrun is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="VERIFICATION_NOT_FOUND",
            title="Verification Not Found",
            detail=f"Verification '{verification_id}' does not exist.",
        )
    return vrun


def _require_diagnosis(diagnosis_id: uuid.UUID, db: Session) -> FailureDiagnosis:
    diag = db.get(FailureDiagnosis, diagnosis_id)
    if diag is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="DIAGNOSIS_NOT_FOUND",
            title="Diagnosis Not Found",
            detail=f"Diagnosis '{diagnosis_id}' does not exist.",
        )
    return diag


def _require_repair(repair_id: uuid.UUID, db: Session) -> RepairProposal:
    rep = db.get(RepairProposal, repair_id)
    if rep is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="REPAIR_NOT_FOUND",
            title="Repair Proposal Not Found",
            detail=f"Repair proposal '{repair_id}' does not exist.",
        )
    return rep


def _to_diagnosis_response(row: FailureDiagnosis) -> DiagnosisDetailResponse:
    return DiagnosisDetailResponse(
        diagnosis_id=row.id,
        verification_run_id=row.verification_run_id,
        test_code=row.test_code,
        program_id=row.program_id,
        failure_category=row.failure_category or row.likely_category,
        diagnosis_status=row.diagnosis_status,
        confidence=row.confidence,
        root_cause_hypothesis=row.root_cause_hypothesis,
        evidence_summary=row.evidence_summary,
        is_hypothesis=row.is_hypothesis,
        generation_mode=row.generation_mode,
        cobol_source_refs=row.cobol_source_refs,
        java_traceability_refs=row.java_traceability_refs,
        related_rule_ids=row.related_rule_ids,
        ir_node_ids=row.ir_node_ids,
        original_output=row.original_output,
        generated_output=row.generated_output,
        analysis=StructuredFailureAnalysis.model_validate(row.analysis_payload) if row.analysis_payload else None,
        rca=RootCauseAnalysisOutput.model_validate(row.rca_payload) if row.rca_payload else None,
        created_at=row.created_at,
    )


def _to_repair_response(prop: RepairProposal, db: Session) -> RepairProposalDetailResponse:
    patches = list(
        db.scalars(
            select(RepairPatch)
            .where(RepairPatch.repair_proposal_id == prop.id)
            .order_by(RepairPatch.patch_version.desc())
        ).all()
    )
    approvals = list(
        db.scalars(
            select(RepairApproval)
            .where(RepairApproval.repair_proposal_id == prop.id)
            .order_by(RepairApproval.created_at.asc())
        ).all()
    )
    executions = list(
        db.scalars(
            select(RepairExecution)
            .where(RepairExecution.repair_proposal_id == prop.id)
            .order_by(RepairExecution.created_at.asc())
        ).all()
    )
    regressions = list(
        db.scalars(
            select(RepairRegressionRun)
            .where(RepairRegressionRun.repair_proposal_id == prop.id)
            .order_by(RepairRegressionRun.created_at.desc())
        ).all()
    )

    return RepairProposalDetailResponse(
        repair_id=prop.id,
        project_id=prop.project_id,
        migration_run_id=prop.migration_run_id,
        verification_run_id=prop.verification_run_id,
        diagnosis_id=prop.diagnosis_id,
        attempt_number=prop.attempt_number,
        max_attempts=prop.max_attempts,
        status=prop.status,
        target_relative_path=prop.target_relative_path,
        risk_level=prop.risk_level,
        summary=prop.summary,
        applied_migration_run_id=prop.applied_migration_run_id,
        rolled_back_at=prop.rolled_back_at,
        patches=[
            RepairPatchResponse(
                patch_id=p.id,
                patch_version=p.patch_version,
                target_relative_path=p.target_relative_path,
                original_sha256=p.original_sha256,
                patched_sha256=p.patched_sha256,
                unified_diff=p.unified_diff,
                patch_applicable=p.patch_applicable,
                static_validation_passed=bool(p.static_validation_payload.get("is_valid", False)),
                static_validation_errors=[
                    str(d.get("message", ""))
                    for d in p.static_validation_payload.get("diagnostics", [])
                    if d.get("severity") == "ERROR"
                ],
                created_at=p.created_at,
            )
            for p in patches
        ],
        approvals=[
            RepairApprovalResponse(
                id=a.id,
                decision=a.decision,
                reviewer=a.reviewer,
                comment=a.comment,
                created_at=a.created_at,
            )
            for a in approvals
        ],
        executions=[
            RepairExecutionResponse(
                id=e.id,
                source_migration_run_id=e.source_migration_run_id,
                new_migration_run_id=e.new_migration_run_id,
                execution_status=e.execution_status,
                compilation_status=e.compilation_status,
                detail=e.detail,
                created_at=e.created_at,
            )
            for e in executions
        ],
        regressions=[
            RepairRegressionResponse(
                id=r.id,
                previous_verification_id=r.previous_verification_id,
                new_verification_id=r.new_verification_id,
                correction_verified=r.correction_verified,
                final_status=r.final_status,
                delta=RegressionDeltaComparison.model_validate(r.delta_payload),
                created_at=r.created_at,
            )
            for r in regressions
        ],
        created_at=prop.created_at,
        updated_at=prop.updated_at,
    )


@router.post(
    "/verifications/{verification_id}/diagnose",
    response_model=list[DiagnosisDetailResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Run Evidence-Driven Failure Analysis & Structured RCA on M5 Failures",
)
def diagnose_verification_failures(
    verification_id: uuid.UUID,
    request: Request,
    payload: DiagnoseRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("repair:diagnose")),
    db: Session = Depends(get_db),
) -> list[DiagnosisDetailResponse]:
    vrun = _require_verification(verification_id, db)
    migration = db.get(MigrationRun, vrun.migration_run_id)
    if migration is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MIGRATION_NOT_FOUND",
            title="Migration Not Found",
            detail="Associated migration run no longer exists.",
        )

    comparisons = list(
        db.scalars(
            select(ComparisonResult)
            .where(
                ComparisonResult.verification_run_id == vrun.id,
                ComparisonResult.outcome != "EQUIVALENT",
            )
            .order_by(ComparisonResult.test_code)
        ).all()
    )
    if not comparisons:
        return []

    tc_rows = (
        list(db.scalars(select(TestCaseRecord).where(TestCaseRecord.test_suite_id == vrun.test_suite_id)).all())
        if vrun.test_suite_id
        else []
    )
    tc_by_code = {t.test_code: t for t in tc_rows}

    exec_rows = list(db.scalars(select(TestExecution).where(TestExecution.verification_run_id == vrun.id)).all())
    exec_by_key = {(e.test_code, e.runtime_target): e for e in exec_rows}

    migration_ir = MigrationIR.model_validate(migration.migration_ir_payload)
    rule_rows = list(db.scalars(select(BusinessRule).where(BusinessRule.project_id == migration.project_id)).all())
    rules = [BusinessRuleSchema.model_validate(r.rule_payload) for r in rule_rows if r.rule_payload]
    trace_rows = list(
        db.scalars(select(MigrationTraceabilityRecord).where(MigrationTraceabilityRecord.migration_run_id == migration.id)).all()
    )
    traceability = [
        MigrationTraceabilityEntry(
            trace_id=f"TRC-{i + 1:05d}",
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
        for i, t in enumerate(trace_rows)
    ]

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    enable_ai = payload.enable_ai_rca if payload else True
    llm = (
        getattr(request.app.state, "llm_provider_override", None) or build_llm_provider(settings)
        if enable_ai
        else None
    )

    analyzer = FailureAnalysisEngine()
    rca_agent = RootCauseAgent()
    created: list[FailureDiagnosis] = []

    for cmp_row in comparisons:
        tc = tc_by_code.get(cmp_row.test_code)
        c_exec = exec_by_key.get((cmp_row.test_code, "COBOL"))
        j_exec = exec_by_key.get((cmp_row.test_code, "JAVA"))

        fa = analyzer.analyze_failure(
            verification_id=str(vrun.id),
            migration_id=str(migration.id),
            generated_dir=Path(migration.output_dir),
            migration_ir=migration_ir,
            rules=rules,
            traceability=traceability,
            test_code=cmp_row.test_code,
            program_id=cmp_row.program_id,
            test_category=tc.category if tc else "NORMAL",
            test_input=tc.input_values if tc else {},
            related_rule_ids=tc.related_rule_ids if tc else [],
            source_references=tc.source_references if tc else [],
            outcome=cmp_row.outcome,
            inconclusive_reason=cmp_row.inconclusive_reason,
            mismatch_categories=cmp_row.mismatch_categories,
            comparisons_payload=cmp_row.comparisons_payload,
            cobol_stdout=c_exec.raw_stdout if c_exec else "",
            cobol_stderr=c_exec.raw_stderr if c_exec else "",
            java_stdout=j_exec.raw_stdout if j_exec else "",
            java_stderr=j_exec.raw_stderr if j_exec else "",
        )
        rca = rca_agent.analyze(failure=fa, rules=rules, llm_provider=llm)

        diag_row = FailureDiagnosis(
            verification_run_id=vrun.id,
            test_code=cmp_row.test_code,
            program_id=cmp_row.program_id,
            likely_category=fa.failure_category,
            confidence=rca.confidence,
            root_cause_hypothesis=rca.suspected_root_cause,
            evidence_summary="; ".join(fa.evidence_notes[:3]),
            is_hypothesis=not rca.is_confirmed,
            auto_applied=False,
            generation_mode=rca.generation_mode,
            cobol_source_refs=fa.original_source_refs,
            java_traceability_refs=fa.generated_java_refs,
            related_rule_ids=fa.business_rule_ids,
            suggested_review_action=rca.proposed_correction,
            failure_category=fa.failure_category,
            diagnosis_status="DIAGNOSIS_COMPLETE" if fa.diagnosis_status != "INSUFFICIENT_EVIDENCE" else "REVIEW_REQUIRED",
            ir_node_ids=fa.ir_node_ids,
            original_output=fa.original_output,
            generated_output=fa.generated_output,
            analysis_payload=fa.model_dump(mode="json"),
            rca_payload=rca.model_dump(mode="json"),
        )
        db.add(diag_row)
        db.flush()
        created.append(diag_row)

    record_audit_event(
        db,
        event_type="REPAIR_DIAGNOSIS_COMPLETED",
        entity_type="verification_run",
        entity_id=str(vrun.id),
        project_id=vrun.project_id,
        migration_id=vrun.migration_run_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"diagnoses_created": len(created)},
    )
    db.commit()
    return [_to_diagnosis_response(d) for d in created]


@router.get(
    "/verifications/{verification_id}/diagnoses",
    response_model=list[DiagnosisDetailResponse],
    summary="List Structured Failure Diagnoses for a Verification Run",
)
def list_verification_diagnoses(
    verification_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> list[DiagnosisDetailResponse]:
    _require_verification(verification_id, db)
    rows = list(
        db.scalars(
            select(FailureDiagnosis)
            .where(FailureDiagnosis.verification_run_id == verification_id)
            .order_by(FailureDiagnosis.created_at.desc(), FailureDiagnosis.test_code)
        ).all()
    )
    return [_to_diagnosis_response(r) for r in rows]


@router.get(
    "/diagnoses/{diagnosis_id}",
    response_model=DiagnosisDetailResponse,
    summary="Get Full Diagnosis & RCA Details",
)
def get_diagnosis_detail(
    diagnosis_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> DiagnosisDetailResponse:
    return _to_diagnosis_response(_require_diagnosis(diagnosis_id, db))


@router.post(
    "/diagnoses/{diagnosis_id}/propose-fix",
    response_model=RepairProposalDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate Unified Diff Repair Proposal (Does Not Mutate Generated Artifacts)",
)
def propose_fix_for_diagnosis(
    diagnosis_id: uuid.UUID,
    payload: ProposeFixRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("repair:propose")),
    db: Session = Depends(get_db),
) -> RepairProposalDetailResponse:
    diag = _require_diagnosis(diagnosis_id, db)
    vrun = _require_verification(diag.verification_run_id, db)
    migration = db.get(MigrationRun, vrun.migration_run_id)
    if migration is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MIGRATION_NOT_FOUND",
            title="Migration Not Found",
            detail="Associated migration run no longer exists.",
        )

    req = payload or ProposeFixRequest()
    prior_attempts = db.scalar(
        select(func.count(RepairProposal.id)).where(RepairProposal.verification_run_id == vrun.id)
    ) or 0
    if prior_attempts >= req.max_attempts:
        raise LegacyXError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="REPAIR_ATTEMPT_LIMIT_EXCEEDED",
            title="Max Repair Attempts Exceeded",
            detail=(
                f"Reached maximum configured automated repair attempts ({req.max_attempts}) for this verification chain. "
                "Human engineering intervention is required."
            ),
        )

    rca = RootCauseAnalysisOutput.model_validate(diag.rca_payload) if diag.rca_payload else None
    target_rel = req.target_relative_path or (rca.target_file_hint if rca else None)
    if not target_rel and diag.java_traceability_refs:
        target_rel = diag.java_traceability_refs[0].get("generated_file")
    if not target_rel:
        raise LegacyXError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="NO_PATCH_TARGET_RESOLVED",
            title="No Target File Resolved",
            detail="Provide target_relative_path or ensure Java traceability exists.",
        )

    patch_bundle = SafePatchService().build_patch_proposal(
        authorized_migration_dir=Path(migration.output_dir),
        target_relative_path=target_rel,
        search_snippet=req.search_snippet or (rca.search_snippet if rca else None),
        replace_snippet=req.replace_snippet or (rca.replace_snippet if rca else None),
        explicit_patched_content=req.explicit_patched_content,
        fallback_comment=diag.suggested_review_action,
    )

    prop = RepairProposal(
        project_id=vrun.project_id,
        migration_run_id=migration.id,
        verification_run_id=vrun.id,
        diagnosis_id=diag.id,
        attempt_number=prior_attempts + 1,
        max_attempts=req.max_attempts,
        status="PATCH_PROPOSED" if patch_bundle.patch_applicable else "REVIEW_REQUIRED",
        target_relative_path=patch_bundle.target_relative_path,
        risk_level=rca.risk_level if rca else "MEDIUM",
        summary=rca.proposed_correction if rca else diag.suggested_review_action,
        proposed_by_actor_id=str(actor.user_id) if actor.user_id else None,
    )
    db.add(prop)
    db.flush()

    db.add(
        RepairPatch(
            repair_proposal_id=prop.id,
            patch_version=1,
            target_relative_path=patch_bundle.target_relative_path,
            original_sha256=patch_bundle.original_sha256,
            patched_sha256=patch_bundle.patched_sha256,
            unified_diff=patch_bundle.unified_diff,
            patched_content=patch_bundle.patched_content,
            patch_applicable=patch_bundle.patch_applicable,
            static_validation_payload=patch_bundle.static_validation.model_dump(mode="json"),
        )
    )
    record_audit_event(
        db,
        event_type="REPAIR_PATCH_PROPOSED",
        entity_type="repair_proposal",
        entity_id=str(prop.id),
        project_id=vrun.project_id,
        migration_id=migration.id,
        version_tag=migration.version_tag,
        actor_id=actor.user_id,
        actor_role=actor.role,
        artifact_hashes={"original_sha256": patch_bundle.original_sha256, "patched_sha256": patch_bundle.patched_sha256},
        payload={
            "target": patch_bundle.target_relative_path,
            "patch_applicable": patch_bundle.patch_applicable,
            "attempt_number": prop.attempt_number,
        },
    )
    db.commit()
    db.refresh(prop)
    return _to_repair_response(prop, db)


@router.get(
    "/migrations/{migration_id}/repairs",
    response_model=list[RepairProposalDetailResponse],
    summary="List Repair Proposals for a Migration",
)
def list_migration_repairs(
    migration_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> list[RepairProposalDetailResponse]:
    rows = list(
        db.scalars(
            select(RepairProposal)
            .where(RepairProposal.migration_run_id == migration_id)
            .order_by(RepairProposal.created_at.desc())
        ).all()
    )
    return [_to_repair_response(r, db) for r in rows]


@router.get(
    "/repairs/{repair_id}",
    response_model=RepairProposalDetailResponse,
    summary="Get Full Self-Healing Repair Proposal, Diff, Approvals, and Regression History",
)
def get_repair_detail(
    repair_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("verification:read")),
    db: Session = Depends(get_db),
) -> RepairProposalDetailResponse:
    return _to_repair_response(_require_repair(repair_id, db), db)


@router.post(
    "/repairs/{repair_id}/approve",
    response_model=RepairProposalDetailResponse,
    summary="Explicit Human Approval Gate for Self-Healing Patch",
)
def approve_repair(
    repair_id: uuid.UUID,
    payload: RepairDecisionRequest,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("repair:approve")),
    db: Session = Depends(get_db),
) -> RepairProposalDetailResponse:
    prop = _require_repair(repair_id, db)
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    if (
        not settings.allow_self_repair_approval
        and not actor.is_anonymous_fallback
        and actor.user_id is not None
        and prop.proposed_by_actor_id == str(actor.user_id)
    ):
        record_audit_event(
            db,
            event_type="REPAIR_SELF_APPROVAL_BLOCKED",
            entity_type="repair_proposal",
            entity_id=str(prop.id),
            outcome="DENIED",
            project_id=prop.project_id,
            migration_id=prop.migration_run_id,
            actor_id=actor.user_id,
            actor_role=actor.role,
            payload={"reason": "Proposer cannot approve their own repair proposal (separation of duties)."},
        )
        db.commit()
        raise LegacyXError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="SELF_APPROVAL_PROHIBITED",
            title="Separation of Duties Violation",
            detail="The actor who proposed this repair cannot approve it.",
        )
    if prop.status in ("REJECTED", "ROLLED_BACK"):
        raise LegacyXError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="INVALID_REPAIR_STATE",
            title="Invalid Repair Transition",
            detail=f"Cannot approve repair proposal currently in state '{prop.status}'.",
        )
    patch = db.scalar(
        select(RepairPatch).where(RepairPatch.repair_proposal_id == prop.id).order_by(RepairPatch.patch_version.desc())
    )
    if patch is None or not patch.patch_applicable:
        raise LegacyXError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="PATCH_NOT_APPLICABLE",
            title="Patch Not Applicable",
            detail="Cannot approve a repair proposal whose unified patch is not applicable or failed static validation.",
        )

    prop.status = "APPROVED"
    db.add(
        RepairApproval(
            repair_proposal_id=prop.id,
            decision="APPROVED",
            reviewer=payload.reviewer,
            comment=payload.comment,
        )
    )
    record_audit_event(
        db,
        event_type="REPAIR_APPROVED",
        entity_type="repair_proposal",
        entity_id=str(prop.id),
        project_id=prop.project_id,
        migration_id=prop.migration_run_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"reviewer": payload.reviewer},
    )
    db.commit()
    db.refresh(prop)
    return _to_repair_response(prop, db)


@router.post(
    "/repairs/{repair_id}/reject",
    response_model=RepairProposalDetailResponse,
    summary="Explicit Human Rejection of Self-Healing Patch",
)
def reject_repair(
    repair_id: uuid.UUID,
    payload: RepairDecisionRequest,
    actor: AuthenticatedActor = Depends(require_permission("repair:approve")),
    db: Session = Depends(get_db),
) -> RepairProposalDetailResponse:
    prop = _require_repair(repair_id, db)
    prop.status = "REJECTED"
    db.add(
        RepairApproval(
            repair_proposal_id=prop.id,
            decision="REJECTED",
            reviewer=payload.reviewer,
            comment=payload.comment,
        )
    )
    record_audit_event(
        db,
        event_type="REPAIR_REJECTED",
        entity_type="repair_proposal",
        entity_id=str(prop.id),
        project_id=prop.project_id,
        migration_id=prop.migration_run_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"reviewer": payload.reviewer, "comment": payload.comment},
    )
    db.commit()
    db.refresh(prop)
    return _to_repair_response(prop, db)


@router.post(
    "/repairs/{repair_id}/apply",
    response_model=RepairProposalDetailResponse,
    summary="Apply Approved Patch into a New Immutable Migration Version (Never Mutates Original)",
)
def apply_approved_repair(
    repair_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("repair:apply")),
    db: Session = Depends(get_db),
) -> RepairProposalDetailResponse:
    prop = _require_repair(repair_id, db)
    if prop.status != "APPROVED":
        raise LegacyXError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="REPAIR_APPROVAL_REQUIRED",
            title="Human Approval Required",
            detail=f"Repair proposal must be APPROVED before applying (current state: '{prop.status}').",
        )

    patch = db.scalar(
        select(RepairPatch).where(RepairPatch.repair_proposal_id == prop.id).order_by(RepairPatch.patch_version.desc())
    )
    src_mig = db.get(MigrationRun, prop.migration_run_id)
    if patch is None or src_mig is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="REPAIR_SOURCE_MISSING",
            title="Patch or Source Migration Missing",
            detail="Cannot apply repair without source migration and patch record.",
        )

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    max_ver = db.scalar(
        select(func.max(MigrationRun.version_number)).where(MigrationRun.project_id == src_mig.project_id)
    ) or src_mig.version_number
    next_ver = max_ver + 1
    version_tag = f"v{next_ver}"
    new_dir = settings.generated_storage_dir / str(src_mig.project_id) / version_tag

    rebuilt_files = SafePatchService().apply_patch_to_new_version(
        source_migration_dir=Path(src_mig.output_dir),
        new_migration_dir=new_dir,
        target_relative_path=patch.target_relative_path,
        expected_original_sha256=patch.original_sha256,
        patched_content=patch.patched_content,
    )

    compiler_override = getattr(request.app.state, "compilation_service_override", None)
    compiler = compiler_override or CompilationService(
        docker_image=settings.docker_java_image,
        timeout_seconds=settings.sandbox_timeout_seconds,
    )
    comp_res = compiler.compile_project(project_dir=new_dir, traceability=[])

    new_mig_id = uuid.uuid4()
    new_mig = MigrationRun(
        id=new_mig_id,
        project_id=src_mig.project_id,
        analysis_result_id=src_mig.analysis_result_id,
        version_number=next_ver,
        version_tag=version_tag,
        output_dir=str(new_dir),
        lifecycle_state="COMPILED" if comp_res.status == "COMPILED" else ("COMPILE_FAILED" if comp_res.status == "COMPILE_FAILED" else "VALIDATED"),
        validation_status="PASSED",
        compilation_status=comp_res.status,
        verification_status="NOT_VERIFIED_M5_PENDING",
        approval_status="PENDING_APPROVAL",
        migration_ir_payload=src_mig.migration_ir_payload,
        plan_payload=src_mig.plan_payload,
        validation_payload={"is_valid": True, "errors": [], "warnings": [f"Patched from {src_mig.version_tag} via repair {prop.id}."]},
        compilation_payload=comp_res.model_dump(mode="json"),
        report_payload={**src_mig.report_payload, "version_tag": version_tag, "compilation_status": comp_res.status},
    )
    db.add(new_mig)
    db.flush()

    for rel, frec in rebuilt_files.items():
        db.add(
            GeneratedArtifact(
                project_id=src_mig.project_id,
                migration_run_id=new_mig.id,
                relative_path=rel,
                artifact_type=frec.artifact_type,
                sha256=frec.sha256,
                line_count=frec.line_count,
                compile_status=comp_res.status,
                approval_status="PENDING_APPROVAL",
                provenance_map={"version_tag": version_tag, "repaired_from": str(src_mig.id)},
            )
        )

    old_traces = list(
        db.scalars(select(MigrationTraceabilityRecord).where(MigrationTraceabilityRecord.migration_run_id == src_mig.id)).all()
    )
    for tr in old_traces:
        db.add(
            MigrationTraceabilityRecord(
                migration_run_id=new_mig.id,
                program_id=tr.program_id,
                generated_file=tr.generated_file,
                target_class=tr.target_class,
                target_method=tr.target_method,
                target_start_line=tr.target_start_line,
                target_end_line=tr.target_end_line,
                original_file=tr.original_file,
                original_start_line=tr.original_start_line,
                original_end_line=tr.original_end_line,
                ir_node_id=tr.ir_node_id,
                business_rule_ids=tr.business_rule_ids,
                transformation_method=tr.transformation_method,
                validation_status="REPAIRED",
            )
        )

    prop.status = "PATCH_APPLIED" if comp_res.status != "COMPILE_FAILED" else "REVIEW_REQUIRED"
    prop.applied_migration_run_id = new_mig.id
    db.add(
        RepairExecution(
            repair_proposal_id=prop.id,
            source_migration_run_id=src_mig.id,
            new_migration_run_id=new_mig.id,
            execution_status="APPLIED" if comp_res.status != "COMPILE_FAILED" else "COMPILE_FAILED",
            compilation_status=comp_res.status,
            detail=f"Applied unified patch into migration {version_tag} ({comp_res.detail}).",
        )
    )
    record_audit_event(
        db,
        event_type="REPAIR_PATCH_APPLIED",
        entity_type="repair_proposal",
        entity_id=str(prop.id),
        project_id=src_mig.project_id,
        migration_id=new_mig.id,
        version_tag=version_tag,
        actor_id=actor.user_id,
        actor_role=actor.role,
        artifact_hashes={"original_sha256": patch.original_sha256, "patched_sha256": patch.patched_sha256},
        payload={"new_migration_id": str(new_mig.id), "version_tag": version_tag, "compilation_status": comp_res.status},
    )
    db.commit()
    db.refresh(prop)
    return _to_repair_response(prop, db)


@router.post(
    "/repairs/{repair_id}/validate",
    response_model=RepairProposalDetailResponse,
    summary="Execute Post-Patch Regression Verification and Compare Deltas vs Previous Run",
)
def validate_applied_repair(
    repair_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("repair:validate")),
    db: Session = Depends(get_db),
) -> RepairProposalDetailResponse:
    prop = _require_repair(repair_id, db)
    if prop.applied_migration_run_id is None:
        raise LegacyXError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="REPAIR_NOT_APPLIED",
            title="Repair Not Yet Applied",
            detail="Apply the approved patch (/apply) before validating regression behavior.",
        )

    new_mig = db.get(MigrationRun, prop.applied_migration_run_id)
    prev_vrun = _require_verification(prop.verification_run_id, db)
    if new_mig is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MIGRATION_NOT_FOUND",
            title="Patched Migration Not Found",
            detail="Patched migration version no longer exists.",
        )

    prev_tc_rows = (
        list(db.scalars(select(TestCaseRecord).where(TestCaseRecord.test_suite_id == prev_vrun.test_suite_id)).all())
        if prev_vrun.test_suite_id
        else []
    )
    prev_outcomes = {t.test_code: t.execution_status for t in prev_tc_rows}
    prop.status = "REGRESSION_PENDING"
    db.flush()

    new_ver_detail = execute_and_persist_verification_for_run(
        migration=new_mig,
        request=request,
        db=db,
        policy=NormalizationPolicy.model_validate(prev_vrun.normalization_policy or {}),
        enable_ai_tests=False,
        enable_ai_diagnosis=False,
        previous_verification_id=prev_vrun.id,
        previous_outcomes=prev_outcomes,
        trigger_reason=f"REPAIR_VALIDATION:{prop.id}",
    )

    delta = evaluate_regression_delta(
        previous_verification_id=str(prev_vrun.id),
        previous_passed=prev_vrun.passed_cases,
        previous_failed=prev_vrun.failed_cases,
        previous_inconclusive=prev_vrun.inconclusive_cases,
        new_verification_id=str(new_ver_detail.verification_id),
        new_passed=new_ver_detail.passed_cases,
        new_failed=new_ver_detail.failed_cases,
        new_inconclusive=new_ver_detail.inconclusive_cases,
        new_cases_executed=new_ver_detail.cases_executed,
        new_verdict=new_ver_detail.verdict,
        new_run_status=new_ver_detail.run_status,
    )

    prop.status = delta.final_repair_status
    db.add(
        RepairRegressionRun(
            repair_proposal_id=prop.id,
            previous_verification_id=prev_vrun.id,
            new_verification_id=new_ver_detail.verification_id,
            correction_verified=delta.correction_verified,
            final_status=delta.final_status if hasattr(delta, "final_status") else delta.final_repair_status,
            delta_payload=delta.model_dump(mode="json"),
        )
    )
    record_audit_event(
        db,
        event_type="REPAIR_REGRESSION_VALIDATED",
        entity_type="repair_proposal",
        entity_id=str(prop.id),
        project_id=prop.project_id,
        migration_id=new_mig.id,
        version_tag=new_mig.version_tag,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={
            "final_status": delta.final_repair_status,
            "correction_verified": delta.correction_verified,
            "new_verification_id": str(new_ver_detail.verification_id),
        },
    )
    db.commit()
    db.refresh(prop)
    return _to_repair_response(prop, db)


@router.post(
    "/repairs/{repair_id}/rollback",
    response_model=RepairProposalDetailResponse,
    summary="Roll Back Repair Proposal While Preserving Full History & Original Migration Version",
)
def rollback_repair(
    repair_id: uuid.UUID,
    payload: RepairDecisionRequest,
    actor: AuthenticatedActor = Depends(require_permission("repair:approve")),
    db: Session = Depends(get_db),
) -> RepairProposalDetailResponse:
    prop = _require_repair(repair_id, db)
    prop.status = "ROLLED_BACK"
    prop.rolled_back_at = datetime.now(timezone.utc)
    db.add(
        RepairApproval(
            repair_proposal_id=prop.id,
            decision="ROLLED_BACK",
            reviewer=payload.reviewer,
            comment=payload.comment or "Rolled back to baseline migration version.",
        )
    )
    record_audit_event(
        db,
        event_type="REPAIR_ROLLED_BACK",
        entity_type="repair_proposal",
        entity_id=str(prop.id),
        project_id=prop.project_id,
        migration_id=prop.migration_run_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={"reviewer": payload.reviewer},
    )
    db.commit()
    db.refresh(prop)
    return _to_repair_response(prop, db)
