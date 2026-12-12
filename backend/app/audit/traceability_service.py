"""End-to-End 15-Link Traceability Correlation and Completeness Reporting (M8 Phase 2)."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    AnalysisResult,
    BusinessRule,
    ComparisonResult,
    DependencyAdapterRun,
    DependencyInventory,
    FailureDiagnosis,
    GeneratedArtifact,
    MigrationRun,
    MigrationTraceabilityRecord,
    Project,
    RepairApproval,
    RepairPatch,
    RepairProposal,
    RepairRegressionRun,
    SourceFile,
    TestCaseRecord,
    TestExecution,
    TestSuite,
    VerificationRun,
)


class TraceabilityChainItem(BaseModel):
    """Unified 15-link provenance chain anchored cleanly to real database evidence."""

    trace_id: str
    mapping_precision: str  # EXACT | APPROXIMATE | INCOMPLETE
    # 1-2. COBOL Source & span
    source_file: str
    source_sha256: str | None = None
    source_line_range: str
    # 3-5. AST/IR -> Business Rules -> Migration IR
    ast_ir_node_id: str
    program_id: str
    migration_ir_element: str
    business_rules: list[dict[str, Any]] = Field(default_factory=list)
    # 6. Generated Java file & lines
    generated_file: str
    target_class: str
    target_method: str
    java_line_range: str
    target_sha256: str | None = None
    transformation_method: str
    validation_status: str
    # 7. Dependency adapters
    dependency_adapters: list[dict[str, Any]] = Field(default_factory=list)
    # 8-11. Test case -> COBOL exec -> Java exec -> Differential Comparison
    test_cases: list[dict[str, Any]] = Field(default_factory=list)
    cobol_execution_summary: dict[str, Any] = Field(default_factory=dict)
    java_execution_summary: dict[str, Any] = Field(default_factory=dict)
    comparison_summary: dict[str, Any] = Field(default_factory=dict)
    # 12-15. Diagnosis -> Repair Proposal & Patch -> Approved Version -> Regression
    failure_diagnoses: list[dict[str, Any]] = Field(default_factory=list)
    repair_history: list[dict[str, Any]] = Field(default_factory=list)
    migration_version: dict[str, Any] = Field(default_factory=dict)
    regression_results: list[dict[str, Any]] = Field(default_factory=list)


class TraceabilityCompletenessSummary(BaseModel):
    total_cobol_statements: int
    mapped_cobol_statements: int
    cobol_coverage_pct: float
    total_business_rules: int
    rules_with_java_mapping: int
    rules_with_test_coverage: int
    rule_coverage_pct: float
    total_generated_artifacts: int
    unmapped_java_artifacts: list[str] = Field(default_factory=list)
    source_elements_without_target: list[dict[str, Any]] = Field(default_factory=list)
    unsupported_constructs: list[dict[str, Any]] = Field(default_factory=list)


class ProjectTraceabilityReport(BaseModel):
    project_id: uuid.UUID
    project_name: str
    migration_id: uuid.UUID | None = None
    version_tag: str | None = None
    lifecycle_states: list[str] = Field(default_factory=list)
    completeness: TraceabilityCompletenessSummary
    links: list[TraceabilityChainItem] = Field(default_factory=list)


def derive_distinct_lifecycle_states(
    *,
    mig: MigrationRun | None,
    ver: VerificationRun | None,
    repairs: list[RepairProposal],
) -> list[str]:
    """Preserve explicit non-collapsed lifecycle states matching M8 Phase 8 governance."""
    if mig is None:
        return ["NOT_VERIFIED"]
    states: list[str] = ["GENERATED"]
    rep = mig.report_payload or {}
    val_rep = mig.validation_payload or rep.get("validation") or {}
    if val_rep.get("is_valid") or mig.lifecycle_state in ("VALIDATED", "COMPILED", "APPROVED", "REJECTED"):
        states.append("VALIDATED")
    if mig.compilation_status == "COMPILED":
        states.append("COMPILED")
    if mig.compilation_status == "TOOLING_UNAVAILABLE":
        states.append("TOOLING_UNAVAILABLE")

    if ver is None:
        states.append("NOT_VERIFIED")
    elif ver.run_status == "TOOLING_UNAVAILABLE" or ver.cases_executed == 0:
        states.append("TOOLING_UNAVAILABLE")
        states.append("NOT_VERIFIED")
    elif ver.verdict in ("VERIFIED_EQUIVALENT", "PASSED_WITH_COVERAGE_GAPS") and ver.failed_cases == 0 and ver.passed_cases > 0:
        states.append("VERIFIED")
    else:
        states.append("NOT_VERIFIED")

    if mig.approval_status == "APPROVED":
        states.append("APPROVED")
    elif mig.approval_status == "REJECTED":
        states.append("REJECTED")

    if any(r.status == "REGRESSION_PASSED" for r in repairs):
        if "VERIFIED" not in states:
            states.append("VERIFIED")

    return list(dict.fromkeys(states))


def build_project_traceability(
    db: Session,
    *,
    project: Project,
    migration_id: uuid.UUID | None = None,
) -> ProjectTraceabilityReport:
    """Correlate all 15 M1-M8 traceability links directly from stored DB rows without inventing links."""
    sources = list(db.scalars(select(SourceFile).where(SourceFile.project_id == project.id)).all())
    source_sha_by_path = {s.relative_path: s.sha256 for s in sources}

    latest_analysis = db.scalar(
        select(AnalysisResult).where(AnalysisResult.project_id == project.id).order_by(AnalysisResult.created_at.desc()).limit(1)
    )
    rules = list(db.scalars(select(BusinessRule).where(BusinessRule.project_id == project.id)).all())
    rule_by_code = {r.rule_code: r for r in rules}

    mig: MigrationRun | None = None
    if migration_id is not None:
        mig = db.get(MigrationRun, migration_id)
        if mig is not None and mig.project_id != project.id:
            mig = None
    else:
        mig = db.scalar(
            select(MigrationRun)
            .where(MigrationRun.project_id == project.id)
            .order_by(MigrationRun.version_number.desc(), MigrationRun.created_at.desc())
            .limit(1)
        )

    traces = (
        list(db.scalars(select(MigrationTraceabilityRecord).where(MigrationTraceabilityRecord.migration_run_id == mig.id)).all())
        if mig is not None
        else []
    )
    artifacts = (
        list(db.scalars(select(GeneratedArtifact).where(GeneratedArtifact.migration_run_id == mig.id)).all())
        if mig is not None
        else []
    )
    art_sha_by_path = {a.relative_path: a.sha256 for a in artifacts}

    deps = list(db.scalars(select(DependencyInventory).where(DependencyInventory.project_id == project.id)).all())
    adapter_runs = list(
        db.scalars(
            select(DependencyAdapterRun)
            .join(DependencyInventory, DependencyAdapterRun.dependency_code == DependencyInventory.dependency_code)
            .where(DependencyInventory.project_id == project.id)
        ).all()
    ) if deps else []

    all_migs = list(
        db.scalars(select(MigrationRun).where(MigrationRun.project_id == project.id).order_by(MigrationRun.version_number.asc())).all()
    )
    mig_by_id = {m.id: m for m in all_migs}

    latest_ver: VerificationRun | None = None
    if mig is not None:
        latest_ver = db.scalar(
            select(VerificationRun)
            .where(VerificationRun.migration_run_id == mig.id)
            .order_by(VerificationRun.version_number.desc(), VerificationRun.created_at.desc())
            .limit(1)
        )
    if latest_ver is None:
        latest_ver = db.scalar(
            select(VerificationRun)
            .where(VerificationRun.project_id == project.id)
            .order_by(VerificationRun.created_at.desc())
            .limit(1)
        )

    test_cases: list[TestCaseRecord] = []
    comparisons: list[ComparisonResult] = []
    cobol_execs_by_code: dict[str, TestExecution] = {}
    java_execs_by_code: dict[str, TestExecution] = {}
    diagnoses: list[FailureDiagnosis] = []
    if latest_ver is not None:
        if latest_ver.test_suite_id:
            test_cases = list(db.scalars(select(TestCaseRecord).where(TestCaseRecord.test_suite_id == latest_ver.test_suite_id)).all())
        comparisons = list(db.scalars(select(ComparisonResult).where(ComparisonResult.verification_run_id == latest_ver.id)).all())
        execs = list(db.scalars(select(TestExecution).where(TestExecution.verification_run_id == latest_ver.id)).all())
        for ex in execs:
            if ex.runtime_target == "COBOL":
                cobol_execs_by_code[ex.test_code] = ex
            elif ex.runtime_target == "JAVA":
                java_execs_by_code[ex.test_code] = ex
        diagnoses = list(db.scalars(select(FailureDiagnosis).where(FailureDiagnosis.verification_run_id == latest_ver.id)).all())

    # Include any project repair proposals (including across versions v2 -> v3!)
    repairs = list(db.scalars(select(RepairProposal).where(RepairProposal.project_id == project.id).order_by(RepairProposal.created_at.asc())).all())
    repair_bundles: list[dict[str, Any]] = []
    regression_entries: list[dict[str, Any]] = []
    for rp in repairs:
        patches = list(db.scalars(select(RepairPatch).where(RepairPatch.repair_proposal_id == rp.id)).all())
        approvals = list(db.scalars(select(RepairApproval).where(RepairApproval.repair_proposal_id == rp.id)).all())
        regs = list(db.scalars(select(RepairRegressionRun).where(RepairRegressionRun.repair_proposal_id == rp.id)).all())
        repair_bundles.append({
            "repair_id": str(rp.id),
            "status": rp.status,
            "target_relative_path": rp.target_relative_path,
            "proposed_by_actor_id": rp.proposed_by_actor_id,
            "applied_migration_run_id": str(rp.applied_migration_run_id) if rp.applied_migration_run_id else None,
            "patches": [
                {
                    "patch_version": p.patch_version,
                    "original_sha256": p.original_sha256,
                    "patched_sha256": p.patched_sha256,
                    "patch_applicable": p.patch_applicable,
                }
                for p in patches
            ],
            "approvals": [
                {"decision": a.decision, "reviewer": a.reviewer, "comment": a.comment}
                for a in approvals
            ],
        })
        for rg in regs:
            regression_entries.append({
                "regression_id": str(rg.id),
                "repair_id": str(rp.id),
                "correction_verified": rg.correction_verified,
                "final_status": rg.final_status,
                "new_verification_id": str(rg.new_verification_id),
                "delta": rg.delta_payload,
            })

    cmp_by_code = {c.test_code: c for c in comparisons}

    links: list[TraceabilityChainItem] = []
    mapped_ir_nodes: set[str] = set()
    mapped_rule_codes: set[str] = set()
    tested_rule_codes: set[str] = {rc for tc in test_cases for rc in (tc.related_rule_ids or [])}
    mapped_java_files: set[str] = set()

    for tr in traces:
        mapped_ir_nodes.add(tr.ir_node_id)
        mapped_java_files.add(tr.generated_file)
        for rc in tr.business_rule_ids or []:
            mapped_rule_codes.add(rc)

        linked_rules = [
            {
                "rule_code": rc,
                "rule_name": rule_by_code[rc].title if rc in rule_by_code else rc,
                "category": rule_by_code[rc].category if rc in rule_by_code else "UNKNOWN",
                "confidence": rule_by_code[rc].confidence if rc in rule_by_code else None,
                "validation_status": rule_by_code[rc].validation_status if rc in rule_by_code else "UNKNOWN",
            }
            for rc in (tr.business_rule_ids or [])
        ]

        # Match dependency adapters by program_id without fabricating links
        linked_deps = [
            {
                "dependency_code": d.dependency_code,
                "name": d.name,
                "category": d.category,
                "review_status": d.human_review_status,
                "adapters": [a.adapter_name for a in adapter_runs if a.dependency_code == d.dependency_code],
            }
            for d in deps
            if d.related_program == tr.program_id or d.name == tr.original_file
        ]

        # Match test cases referencing this program AND overlapping rule IDs or source line references
        tr_rule_set = set(tr.business_rule_ids or [])
        matching_tests = [
            tc
            for tc in test_cases
            if tc.program_id == tr.program_id
            and (
                not tr_rule_set
                or bool(tr_rule_set & set(tc.related_rule_ids or []))
                or any(tr.original_file in sref for sref in (tc.source_references or []))
            )
        ]

        tc_summaries = [
            {
                "test_code": tc.test_code,
                "category": tc.category,
                "execution_status": tc.execution_status,
                "related_rule_ids": tc.related_rule_ids,
            }
            for tc in matching_tests[:12]
        ]
        matched_codes = {tc.test_code for tc in matching_tests}
        cobol_exec_list = [cobol_execs_by_code[c] for c in matched_codes if c in cobol_execs_by_code]
        java_exec_list = [java_execs_by_code[c] for c in matched_codes if c in java_execs_by_code]
        cmp_list = [cmp_by_code[c] for c in matched_codes if c in cmp_by_code]

        matching_diags = [
            {
                "diagnosis_id": str(dg.id),
                "test_code": dg.test_code,
                "failure_category": dg.failure_category,
                "diagnosis_status": dg.diagnosis_status,
            }
            for dg in diagnoses
            if dg.program_id == tr.program_id and (not tr.ir_node_id or tr.ir_node_id in (dg.ir_node_ids or []) or dg.test_code in matched_codes)
        ]

        rel_repairs = [
            rb
            for rb in repair_bundles
            if rb["target_relative_path"] == tr.generated_file
        ]

        precision = "EXACT" if tr.transformation_method in ("DETERMINISTIC", "HYBRID") and tr.validation_status != "UNSUPPORTED" else "APPROXIMATE"
        if not matching_tests and not linked_rules:
            precision = "INCOMPLETE"

        links.append(
            TraceabilityChainItem(
                trace_id=str(tr.id),
                mapping_precision=precision,
                source_file=tr.original_file,
                source_sha256=source_sha_by_path.get(tr.original_file),
                source_line_range=f"{tr.original_file}:{tr.original_start_line}-{tr.original_end_line}",
                ast_ir_node_id=tr.ir_node_id,
                program_id=tr.program_id,
                migration_ir_element=f"{tr.program_id}::{tr.ir_node_id}",
                business_rules=linked_rules,
                generated_file=tr.generated_file,
                target_class=tr.target_class,
                target_method=tr.target_method,
                java_line_range=f"{tr.generated_file}:{tr.target_start_line}-{tr.target_end_line}",
                target_sha256=art_sha_by_path.get(tr.generated_file),
                transformation_method=tr.transformation_method,
                validation_status=tr.validation_status,
                dependency_adapters=linked_deps,
                test_cases=tc_summaries,
                cobol_execution_summary={
                    "executed": len(cobol_exec_list),
                    "completed": sum(1 for e in cobol_exec_list if e.status == "COMPLETED"),
                },
                java_execution_summary={
                    "executed": len(java_exec_list),
                    "completed": sum(1 for e in java_exec_list if e.status == "COMPLETED"),
                },
                comparison_summary={
                    "total": len(cmp_list),
                    "equivalent": sum(1 for c in cmp_list if c.outcome == "EQUIVALENT"),
                    "not_equivalent": sum(1 for c in cmp_list if c.outcome == "NOT_EQUIVALENT"),
                },
                failure_diagnoses=matching_diags,
                repair_history=rel_repairs,
                migration_version={
                    "migration_id": str(mig.id) if mig else None,
                    "version_tag": mig.version_tag if mig else None,
                    "approval_status": mig.approval_status if mig else None,
                    "compilation_status": mig.compilation_status if mig else None,
                },
                regression_results=regression_entries if rel_repairs else [],
            )
        )

    # Identify unmapped COBOL IR statements & unsupported constructs honestly from AnalysisResult
    total_stmts = 0
    unmapped_sources: list[dict[str, Any]] = []
    unsupported: list[dict[str, Any]] = []
    if latest_analysis is not None:
        raw_ir = latest_analysis.ir_payload or {}
        for prog in (raw_ir.get("program_irs") or raw_ir.get("programs") or []):
            prog_id = (prog.get("metadata") or {}).get("program_id") or prog.get("program_id", "")
            for para in prog.get("paragraphs", []):
                for st in para.get("statements", []):
                    total_stmts += 1
                    st_id = st.get("id", "")
                    if st.get("support_status") == "UNSUPPORTED" or st.get("statement_type") in ("EXEC_SQL", "EXEC_CICS"):
                        unsupported.append({
                            "program_id": prog_id,
                            "statement_id": st_id,
                            "verb": st.get("verb"),
                            "note": st.get("support_note") or "Unsupported legacy construct preserved explicitly.",
                            "span": st.get("source_span"),
                        })
                    if st_id and st_id not in mapped_ir_nodes:
                        unmapped_sources.append({
                            "program_id": prog_id,
                            "paragraph": para.get("name"),
                            "statement_id": st_id,
                            "verb": st.get("verb"),
                            "span": st.get("source_span"),
                        })
        for uc in latest_analysis.unsupported_constructs or []:
            unsupported.append(uc)

    mapped_stmts = max(0, total_stmts - len(unmapped_sources)) if total_stmts else len(mapped_ir_nodes)
    cobol_cov = round((mapped_stmts / max(1, total_stmts)) * 100.0, 2) if total_stmts else (100.0 if mapped_ir_nodes else 0.0)

    total_rules = len(rules)
    rule_cov = round((len(mapped_rule_codes) / max(1, total_rules)) * 100.0, 2) if total_rules else 0.0

    unmapped_java = sorted(a.relative_path for a in artifacts if a.relative_path not in mapped_java_files)
    distinct_states = derive_distinct_lifecycle_states(mig=mig, ver=latest_ver, repairs=repairs)

    return ProjectTraceabilityReport(
        project_id=project.id,
        project_name=project.name,
        migration_id=mig.id if mig else None,
        version_tag=mig.version_tag if mig else None,
        lifecycle_states=distinct_states,
        completeness=TraceabilityCompletenessSummary(
            total_cobol_statements=total_stmts,
            mapped_cobol_statements=mapped_stmts,
            cobol_coverage_pct=cobol_cov,
            total_business_rules=total_rules,
            rules_with_java_mapping=len(mapped_rule_codes),
            rules_with_test_coverage=len(tested_rule_codes),
            rule_coverage_pct=rule_cov,
            total_generated_artifacts=len(artifacts),
            unmapped_java_artifacts=unmapped_java,
            source_elements_without_target=unmapped_sources[:100],
            unsupported_constructs=unsupported[:100],
        ),
        links=links,
    )
