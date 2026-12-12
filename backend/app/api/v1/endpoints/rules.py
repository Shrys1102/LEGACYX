"""FastAPI endpoints for Business Rule Extraction, Traceability, Dependency Graph, and Validation."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm_provider import build_llm_provider
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.audit.ledger import record_audit_event
from app.auth.rbac import AuthenticatedActor, check_project_access, require_permission
from app.business_rules.dependency_graph import build_rule_dependency_graph
from app.business_rules.orchestrator import run_rule_extraction
from app.business_rules.schemas import (
    AIInterpretationPayload,
    BusinessRuleSchema,
    ExtractionDiagnostic,
    ExtractionMethod,
    RuleCategory,
    RuleDependencyGraph,
    RuleExtractRequest,
    RuleExtractionRunSummary,
    RuleListResponse,
    RuleSourceTraceResponse,
    RuleValidationRequest,
    RuleValidationStatus,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import LegacyXError
from app.core.security import resolve_within_root
from app.db.session import get_db
from app.ingestion.format_detector import decode_source_bytes
from app.models.entities import (
    AnalysisResult,
    AuditEvent,
    BusinessRule,
    Project,
    RuleDependencyRecord,
    RuleEvidenceRecord,
    RuleExtractionRun,
    RuleValidationRecord,
    SourceFile,
)

router = APIRouter(prefix="/projects/{project_id}/rules", tags=["business_rules"])


def _require_project(project_id: uuid.UUID, db: Session) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROJECT_NOT_FOUND",
            title="Project Not Found",
            detail=f"Project '{project_id}' does not exist.",
        )
    return project


def _row_to_schema(row: BusinessRule) -> BusinessRuleSchema:
    payload = dict(row.rule_payload or {})
    payload["rule_id"] = row.id
    payload["rule_code"] = row.rule_code
    payload["rule_fingerprint"] = row.rule_fingerprint
    payload["project_id"] = row.project_id
    payload["program_id"] = row.program_id
    payload["rule_name"] = row.title
    payload["rule_category"] = row.category
    payload["natural_language_description"] = row.statement
    payload["extraction_method"] = row.extraction_method
    payload["validation_status"] = row.validation_status
    payload["confidence"] = row.confidence if row.confidence is not None else 0.0
    payload["confidence_rationale"] = row.confidence_rationale
    payload["ambiguity_notes"] = list(row.ambiguity_notes or [])
    payload["ai_interpretation"] = (
        AIInterpretationPayload.model_validate(row.ai_interpretation)
        if row.ai_interpretation
        else None
    )
    payload["created_at"] = row.created_at
    payload["updated_at"] = row.updated_at
    return BusinessRuleSchema.model_validate(payload)


@router.post(
    "/extract",
    response_model=RuleExtractionRunSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Extract Business Rules from Parsed COBOL IR",
)
def extract_business_rules(
    project_id: uuid.UUID,
    request: Request,
    payload: RuleExtractRequest | None = None,
    actor: AuthenticatedActor = Depends(require_permission("rules:extract")),
    db: Session = Depends(get_db),
) -> RuleExtractionRunSummary:
    project = _require_project(project_id, db)
    check_project_access(project=project, actor=actor, permission="rules:extract", db=db)

    analysis_row = db.scalar(
        select(AnalysisResult)
        .where(AnalysisResult.project_id == project_id)
        .order_by(AnalysisResult.created_at.desc())
    )
    if analysis_row is None:
        raise LegacyXError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="ANALYSIS_REQUIRED",
            title="COBOL Analysis Required",
            detail="Run static analysis (POST /analysis) before extracting business rules.",
        )

    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    req_cfg = payload or RuleExtractRequest()

    source_rows = list(db.scalars(select(SourceFile).where(SourceFile.project_id == project_id)).all())
    source_texts: dict[str, str] = {}
    source_hashes: dict[str, str] = {}
    for sf in source_rows:
        source_hashes[sf.relative_path] = sf.sha256
        resolved = resolve_within_root(settings.upload_storage_dir, sf.storage_relpath)
        if resolved.is_file():
            text, _ = decode_source_bytes(resolved.read_bytes())
            source_texts[sf.relative_path] = text

    analysis_bundle = ProjectAnalysisBundle.model_validate(analysis_row.ir_payload)
    llm_provider = getattr(request.app.state, "llm_provider_override", None) or build_llm_provider(settings)

    extraction = run_rule_extraction(
        project_id=project.id,
        analysis_bundle=analysis_bundle,
        source_texts_by_file=source_texts,
        source_hashes=source_hashes,
        llm_provider=llm_provider,
        enable_ai_interpretation=req_cfg.enable_ai_interpretation,
        max_rules_for_ai=req_cfg.max_rules_for_ai,
    )

    validated_cnt = sum(1 for r in extraction.rules if r.validation_status == RuleValidationStatus.VALIDATED)
    ambiguous_cnt = sum(
        1
        for r in extraction.rules
        if r.validation_status in (RuleValidationStatus.AMBIGUOUS, RuleValidationStatus.REQUIRES_REVIEW)
    )
    unsupported_cnt = sum(1 for r in extraction.rules if r.validation_status == RuleValidationStatus.UNSUPPORTED)

    run_row = RuleExtractionRun(
        project_id=project.id,
        analysis_result_id=analysis_row.id,
        status="COMPLETED",
        extraction_method=extraction.extraction_method.value,
        llm_provider=extraction.llm_provider,
        llm_model=extraction.llm_model,
        total_rules_extracted=len(extraction.rules),
        validated_count=validated_cnt,
        ambiguous_count=ambiguous_cnt,
        unsupported_count=unsupported_cnt,
        diagnostics_payload=[d.model_dump(mode="json") for d in extraction.diagnostics],
    )
    db.add(run_row)
    db.flush()

    # Upsert rules by stable rule_fingerprint (avoid duplicate rules on repeated extraction runs)
    existing_by_fp = {
        r.rule_fingerprint: r
        for r in db.scalars(select(BusinessRule).where(BusinessRule.project_id == project.id)).all()
    }
    persisted_by_code: dict[str, BusinessRule] = {}

    for rule in extraction.rules:
        existing = existing_by_fp.get(rule.rule_fingerprint)
        payload_dict = rule.model_dump(mode="json")
        if existing is not None:
            existing.analysis_result_id = analysis_row.id
            existing.extraction_run_id = run_row.id
            existing.program_id = rule.program_id
            existing.title = rule.rule_name
            existing.category = rule.rule_category.value
            existing.statement = rule.natural_language_description
            existing.condition_expr = rule.formal_expression.normalized_expression
            existing.source_spans = [s.model_dump(mode="json") for s in rule.source_references]
            existing.extraction_method = rule.extraction_method.value
            existing.confidence = rule.confidence
            existing.confidence_rationale = rule.confidence_rationale
            existing.ambiguity_notes = rule.ambiguity_notes
            existing.rule_payload = payload_dict
            if rule.ai_interpretation is not None:
                existing.ai_interpretation = rule.ai_interpretation.model_dump(mode="json")
            # Preserve human validation decision if already manually validated/rejected
            if existing.validation_status not in ("VALIDATED", "REJECTED"):
                existing.validation_status = rule.validation_status.value
                existing.review_status = rule.validation_status.value
            persisted_by_code[rule.rule_code] = existing
        else:
            row = BusinessRule(
                id=rule.rule_id,
                project_id=project.id,
                analysis_result_id=analysis_row.id,
                extraction_run_id=run_row.id,
                program_id=rule.program_id,
                rule_code=rule.rule_code,
                rule_fingerprint=rule.rule_fingerprint,
                title=rule.rule_name,
                category=rule.rule_category.value,
                statement=rule.natural_language_description,
                condition_expr=rule.formal_expression.normalized_expression,
                source_spans=[s.model_dump(mode="json") for s in rule.source_references],
                extraction_method=rule.extraction_method.value,
                confidence=rule.confidence,
                confidence_rationale=rule.confidence_rationale,
                validation_status=rule.validation_status.value,
                review_status=rule.validation_status.value,
                ambiguity_notes=rule.ambiguity_notes,
                rule_payload=payload_dict,
                ai_interpretation=rule.ai_interpretation.model_dump(mode="json") if rule.ai_interpretation else None,
            )
            db.add(row)
            db.flush()
            for ev in rule.evidence:
                db.add(
                    RuleEvidenceRecord(
                        rule_id=row.id,
                        ir_node_id=ev.ir_node_id,
                        paragraph_name=ev.paragraph_name,
                        verb=ev.verb,
                        source_file=ev.source_span.file,
                        start_line=ev.source_span.start_line,
                        end_line=ev.source_span.end_line,
                        original_statement=ev.original_statement,
                        source_file_sha256=ev.source_file_sha256,
                    )
                )
            persisted_by_code[rule.rule_code] = row

    # Replace project rule dependency edges for latest extraction snapshot
    old_deps = db.scalars(select(RuleDependencyRecord).where(RuleDependencyRecord.project_id == project.id)).all()
    for dep in old_deps:
        db.delete(dep)
    db.flush()

    for edge in extraction.dependency_graph.edges:
        linked_rule_id = None
        if edge.rule_id:
            try:
                linked_rule_id = uuid.UUID(edge.rule_id)
            except ValueError:
                linked_rule_id = None
        db.add(
            RuleDependencyRecord(
                project_id=project.id,
                extraction_run_id=run_row.id,
                source_node=edge.source,
                target_node=edge.target,
                relationship_type=edge.relationship_type,
                rule_id=linked_rule_id,
                source_references=[s.model_dump(mode="json") for s in edge.source_references],
            )
        )

    record_audit_event(
        db,
        event_type="RULES_EXTRACTED",
        entity_type="rule_extraction_run",
        entity_id=str(run_row.id),
        project_id=project.id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={
            "extraction_method": extraction.extraction_method.value,
            "total_rules": len(extraction.rules),
            "ambiguous_count": ambiguous_cnt,
            "unsupported_count": unsupported_cnt,
            "llm_provider": extraction.llm_provider,
        },
    )
    db.commit()
    db.refresh(run_row)

    return RuleExtractionRunSummary(
        run_id=run_row.id,
        project_id=run_row.project_id,
        status=run_row.status,
        extraction_method=ExtractionMethod(run_row.extraction_method),
        llm_provider=run_row.llm_provider,
        llm_model=run_row.llm_model,
        total_rules_extracted=run_row.total_rules_extracted,
        validated_count=run_row.validated_count,
        ambiguous_count=run_row.ambiguous_count,
        unsupported_count=run_row.unsupported_count,
        diagnostics=extraction.diagnostics,
        created_at=run_row.created_at,
    )


@router.get(
    "",
    response_model=RuleListResponse,
    summary="List Extracted Business Rules",
)
def list_business_rules(
    project_id: uuid.UUID,
    category: RuleCategory | None = Query(default=None),
    validation_status: RuleValidationStatus | None = Query(default=None),
    program_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> RuleListResponse:
    proj = _require_project(project_id, db)
    check_project_access(project=proj, actor=actor, permission="project:read", db=db)

    stmt = select(BusinessRule).where(BusinessRule.project_id == project_id)
    if category is not None:
        stmt = stmt.where(BusinessRule.category == category.value)
    if validation_status is not None:
        stmt = stmt.where(BusinessRule.validation_status == validation_status.value)
    if program_id is not None:
        stmt = stmt.where(BusinessRule.program_id == program_id.upper())

    all_rows = list(db.scalars(stmt.order_by(BusinessRule.rule_code.asc())).all())
    sliced = all_rows[offset : offset + limit]
    return RuleListResponse(
        project_id=project_id,
        total=len(all_rows),
        limit=limit,
        offset=offset,
        items=[_row_to_schema(r) for r in sliced],
    )


@router.get(
    "/graph",
    response_model=RuleDependencyGraph,
    summary="Get Business Rule Dependency Graph",
)
def get_business_rule_graph(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> RuleDependencyGraph:
    _require_project(project_id, db)
    rows = list(
        db.scalars(
            select(BusinessRule)
            .where(BusinessRule.project_id == project_id)
            .order_by(BusinessRule.rule_code.asc())
        ).all()
    )
    schemas = [_row_to_schema(r) for r in rows]
    return build_rule_dependency_graph(schemas)


@router.get(
    "/extraction-runs",
    response_model=list[RuleExtractionRunSummary],
    summary="List Rule Extraction Runs",
)
def list_extraction_runs(
    project_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> list[RuleExtractionRunSummary]:
    _require_project(project_id, db)
    runs = list(
        db.scalars(
            select(RuleExtractionRun)
            .where(RuleExtractionRun.project_id == project_id)
            .order_by(RuleExtractionRun.created_at.desc())
        ).all()
    )
    return [
        RuleExtractionRunSummary(
            run_id=r.id,
            project_id=r.project_id,
            status=r.status,
            extraction_method=ExtractionMethod(r.extraction_method),
            llm_provider=r.llm_provider,
            llm_model=r.llm_model,
            total_rules_extracted=r.total_rules_extracted,
            validated_count=r.validated_count,
            ambiguous_count=r.ambiguous_count,
            unsupported_count=r.unsupported_count,
            diagnostics=[ExtractionDiagnostic.model_validate(d) for d in (r.diagnostics_payload or [])],
            created_at=r.created_at,
        )
        for r in runs
    ]


@router.get(
    "/{rule_id}",
    response_model=BusinessRuleSchema,
    summary="Get Business Rule Details",
)
def get_business_rule(
    project_id: uuid.UUID,
    rule_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> BusinessRuleSchema:
    row = db.scalar(
        select(BusinessRule).where(
            BusinessRule.id == rule_id,
            BusinessRule.project_id == project_id,
        )
    )
    if row is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="RULE_NOT_FOUND",
            title="Business Rule Not Found",
            detail=f"Business rule '{rule_id}' was not found in project '{project_id}'.",
        )
    return _row_to_schema(row)


@router.get(
    "/{rule_id}/source",
    response_model=RuleSourceTraceResponse,
    summary="Get Exact Original COBOL Source Traceability for a Rule",
)
def get_business_rule_source_trace(
    project_id: uuid.UUID,
    rule_id: uuid.UUID,
    request: Request,
    actor: AuthenticatedActor = Depends(require_permission("project:read")),
    db: Session = Depends(get_db),
) -> RuleSourceTraceResponse:
    row = db.scalar(
        select(BusinessRule).where(
            BusinessRule.id == rule_id,
            BusinessRule.project_id == project_id,
        )
    )
    if row is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="RULE_NOT_FOUND",
            title="Business Rule Not Found",
            detail=f"Business rule '{rule_id}' was not found in project '{project_id}'.",
        )

    rule = _row_to_schema(row)
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    source_rows = {
        sf.relative_path: sf
        for sf in db.scalars(select(SourceFile).where(SourceFile.project_id == project_id)).all()
    }

    snippets: list[dict[str, object]] = []
    for span in rule.source_references:
        sf = source_rows.get(span.file)
        if sf is None:
            continue
        resolved = resolve_within_root(settings.upload_storage_dir, sf.storage_relpath)
        if not resolved.is_file():
            continue
        text, _ = decode_source_bytes(resolved.read_bytes())
        lines = text.splitlines()
        lo = max(1, span.start_line - 3)
        hi = min(len(lines), span.end_line + 3)
        snippets.append(
            {
                "file": span.file,
                "file_id": str(sf.id),
                "start_line": span.start_line,
                "end_line": span.end_line,
                "context_start_line": lo,
                "lines": [{"line_number": ln, "text": lines[ln - 1]} for ln in range(lo, hi + 1)],
            }
        )

    return RuleSourceTraceResponse(
        rule_id=rule.rule_id,
        rule_code=rule.rule_code,
        program_id=rule.program_id,
        source_references=rule.source_references,
        evidence=rule.evidence,
        source_snippets=snippets,
    )


@router.post(
    "/{rule_id}/validate",
    response_model=BusinessRuleSchema,
    summary="Human Architect Validation / Review Decision for a Business Rule",
)
def validate_business_rule(
    project_id: uuid.UUID,
    rule_id: uuid.UUID,
    payload: RuleValidationRequest,
    actor: AuthenticatedActor = Depends(require_permission("rules:review")),
    db: Session = Depends(get_db),
) -> BusinessRuleSchema:
    row = db.scalar(
        select(BusinessRule).where(
            BusinessRule.id == rule_id,
            BusinessRule.project_id == project_id,
        )
    )
    if row is None:
        raise LegacyXError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="RULE_NOT_FOUND",
            title="Business Rule Not Found",
            detail=f"Business rule '{rule_id}' was not found in project '{project_id}'.",
        )

    prev_status = row.validation_status
    row.validation_status = payload.status
    row.review_status = payload.status

    # Store review_comment on rule_payload without mutating deterministic evidence
    updated_payload = dict(row.rule_payload or {})
    updated_payload["validation_status"] = payload.status
    updated_payload["review_comment"] = payload.comment
    row.rule_payload = updated_payload

    db.add(
        RuleValidationRecord(
            rule_id=row.id,
            reviewer=payload.reviewer.strip(),
            previous_status=prev_status,
            new_status=payload.status,
            comment=payload.comment,
        )
    )
    record_audit_event(
        db,
        event_type="BUSINESS_RULE_REVIEWED",
        entity_type="business_rule",
        entity_id=str(row.id),
        project_id=project_id,
        actor_id=actor.user_id,
        actor_role=actor.role,
        payload={
            "rule_code": row.rule_code,
            "reviewer": payload.reviewer.strip(),
            "previous_status": prev_status,
            "new_status": payload.status,
            "comment": payload.comment,
        },
    )
    db.commit()
    db.refresh(row)
    return _row_to_schema(row)
