"""Machine-readable JSON, HTML, and SHA-256 checksummed ZIP Evidence Export (M8 Phase 6)."""

from __future__ import annotations

import hashlib
import html
import io
import json
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.ledger import verify_audit_chain
from app.audit.traceability_service import (
    build_project_traceability,
    derive_distinct_lifecycle_states,
)
from app.models.entities import (
    AuditEvent,
    BusinessRule,
    DependencyInventory,
    FailureDiagnosis,
    GeneratedArtifact,
    MigrationRun,
    Project,
    RepairApproval,
    RepairPatch,
    RepairProposal,
    RepairRegressionRun,
    SourceFile,
    VerificationRun,
)


def build_evidence_json(
    db: Session,
    *,
    project: Project,
    migration_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Assemble full sanitized evidence JSON excluding secrets, credentials, or token hashes."""
    trace_report = build_project_traceability(db, project=project, migration_id=migration_id)
    chain_check = verify_audit_chain(db, project_id=project.id)

    sources = list(db.scalars(select(SourceFile).where(SourceFile.project_id == project.id).order_by(SourceFile.relative_path)).all())
    rules = list(db.scalars(select(BusinessRule).where(BusinessRule.project_id == project.id).order_by(BusinessRule.rule_code)).all())
    deps = list(db.scalars(select(DependencyInventory).where(DependencyInventory.project_id == project.id)).all())
    migs = list(
        db.scalars(select(MigrationRun).where(MigrationRun.project_id == project.id).order_by(MigrationRun.version_number.asc())).all()
    )
    target_mig = (
        next((m for m in migs if m.id == migration_id), None)
        if migration_id
        else (migs[-1] if migs else None)
    )
    artifacts = (
        list(db.scalars(select(GeneratedArtifact).where(GeneratedArtifact.migration_run_id == target_mig.id).order_by(GeneratedArtifact.relative_path)).all())
        if target_mig
        else []
    )
    vers = list(
        db.scalars(select(VerificationRun).where(VerificationRun.project_id == project.id).order_by(VerificationRun.created_at.desc())).all()
    )
    latest_ver = vers[0] if vers else None
    repairs = list(
        db.scalars(select(RepairProposal).where(RepairProposal.project_id == project.id).order_by(RepairProposal.created_at.asc())).all()
    )

    diag_ids = [r.diagnosis_id for r in repairs]
    diags = (
        list(db.scalars(select(FailureDiagnosis).where(FailureDiagnosis.id.in_(diag_ids))).all())
        if diag_ids
        else []
    )
    if latest_ver is not None and not diags:
        diags = list(db.scalars(select(FailureDiagnosis).where(FailureDiagnosis.verification_run_id == latest_ver.id)).all())

    repair_records: list[dict[str, Any]] = []
    regression_records: list[dict[str, Any]] = []
    for rp in repairs:
        patches = list(db.scalars(select(RepairPatch).where(RepairPatch.repair_proposal_id == rp.id)).all())
        approvals = list(db.scalars(select(RepairApproval).where(RepairApproval.repair_proposal_id == rp.id)).all())
        regs = list(db.scalars(select(RepairRegressionRun).where(RepairRegressionRun.repair_proposal_id == rp.id)).all())
        repair_records.append({
            "repair_id": str(rp.id),
            "status": rp.status,
            "risk_level": rp.risk_level,
            "summary": rp.summary,
            "target_relative_path": rp.target_relative_path,
            "applied_migration_run_id": str(rp.applied_migration_run_id) if rp.applied_migration_run_id else None,
            "patches": [
                {
                    "patch_version": p.patch_version,
                    "original_sha256": p.original_sha256,
                    "patched_sha256": p.patched_sha256,
                    "patch_applicable": p.patch_applicable,
                    "unified_diff": p.unified_diff,
                }
                for p in patches
            ],
            "approvals": [
                {
                    "decision": a.decision,
                    "reviewer": a.reviewer,
                    "comment": a.comment,
                    "created_at": a.created_at.isoformat(),
                }
                for a in approvals
            ],
        })
        for rg in regs:
            regression_records.append({
                "regression_id": str(rg.id),
                "repair_id": str(rp.id),
                "correction_verified": rg.correction_verified,
                "final_status": rg.final_status,
                "previous_verification_id": str(rg.previous_verification_id),
                "new_verification_id": str(rg.new_verification_id),
                "delta": rg.delta_payload,
            })

    audit_rows = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.project_id == project.id)
            .order_by(AuditEvent.sequence_number.asc(), AuditEvent.created_at.asc())
        ).all()
    )

    lifecycle_states = derive_distinct_lifecycle_states(mig=target_mig, ver=latest_ver, repairs=repairs)

    return {
        "export_version": "1.0.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "project_summary": {
            "project_id": str(project.id),
            "name": project.name,
            "description": project.description,
            "status": project.status,
            "manifest_sha256": project.manifest_sha256,
            "distinct_lifecycle_states": lifecycle_states,
        },
        "source_inventory": [
            {
                "relative_path": s.relative_path,
                "classification": s.classification,
                "source_format": s.source_format,
                "sha256": s.sha256,
                "line_count": s.line_count,
            }
            for s in sources
        ],
        "business_rule_inventory": [
            {
                "rule_code": r.rule_code,
                "title": r.title,
                "category": r.category,
                "validation_status": r.validation_status,
                "confidence": r.confidence,
                "source_spans": r.source_spans,
            }
            for r in rules
        ],
        "dependency_inventory": [
            {
                "dependency_code": d.dependency_code,
                "name": d.name,
                "category": d.category,
                "related_program": d.related_program,
                "migration_feasibility": d.migration_feasibility,
                "human_review_status": d.human_review_status,
            }
            for d in deps
        ],
        "migration_summary": {
            "selected_migration_id": str(target_mig.id) if target_mig else None,
            "version_tag": target_mig.version_tag if target_mig else None,
            "compilation_status": target_mig.compilation_status if target_mig else None,
            "approval_status": target_mig.approval_status if target_mig else None,
            "distinct_lifecycle_states": lifecycle_states,
        },
        "migration_version_history": [
            {
                "migration_id": str(m.id),
                "version_number": m.version_number,
                "version_tag": m.version_tag,
                "lifecycle_state": m.lifecycle_state,
                "compilation_status": m.compilation_status,
                "approval_status": m.approval_status,
                "created_at": m.created_at.isoformat(),
            }
            for m in migs
        ],
        "generated_artifact_manifest": [
            {
                "relative_path": a.relative_path,
                "artifact_type": a.artifact_type,
                "sha256": a.sha256,
                "line_count": a.line_count,
                "compile_status": a.compile_status,
                "approval_status": a.approval_status,
            }
            for a in artifacts
        ],
        "compilation_evidence": (
            target_mig.compilation_payload
            or (target_mig.report_payload.get("compilation") if target_mig.report_payload else None)
            if target_mig
            else None
        ),
        "source_to_target_traceability": trace_report.model_dump(mode="json"),
        "unsupported_construct_report": trace_report.completeness.unsupported_constructs,
        "differential_verification_results": [
            {
                "verification_id": str(v.id),
                "migration_run_id": str(v.migration_run_id),
                "version_number": v.version_number,
                "run_status": v.run_status,
                "verdict": v.verdict,
                "claim_scope": v.claim_scope,
                "cases_executed": v.cases_executed,
                "passed_cases": v.passed_cases,
                "failed_cases": v.failed_cases,
                "inconclusive_cases": v.inconclusive_cases,
                "match_percentage": v.match_percentage,
            }
            for v in vers
        ],
        "failure_diagnosis_history": [
            {
                "diagnosis_id": str(d.id),
                "test_code": d.test_code,
                "program_id": d.program_id,
                "failure_category": d.failure_category,
                "diagnosis_status": d.diagnosis_status,
                "confidence": d.confidence,
                "cobol_source_refs": d.cobol_source_refs,
            }
            for d in diags
        ],
        "repair_proposal_and_approval_records": repair_records,
        "final_regression_report": regression_records,
        "audit_chain_integrity": chain_check.model_dump(mode="json"),
        "audit_event_history": [
            {
                "event_id": str(ev.id),
                "sequence_number": ev.sequence_number,
                "timestamp": ev.created_at.isoformat(),
                "actor_id": str(ev.actor_id) if ev.actor_id else None,
                "actor_role": ev.actor_role,
                "migration_id": str(ev.migration_id) if ev.migration_id else None,
                "version_tag": ev.version_tag,
                "event_type": ev.event_type,
                "entity_type": ev.entity_type,
                "entity_id": ev.entity_id,
                "outcome": ev.outcome,
                "correlation_id": ev.correlation_id,
                "artifact_hashes": ev.artifact_hashes,
                "payload": ev.payload,
                "previous_event_hash": ev.previous_event_hash,
                "event_hash": ev.event_hash,
            }
            for ev in audit_rows
        ],
    }


def render_evidence_html(evidence: dict[str, Any]) -> str:
    """Render an XSS-escaped human-readable HTML compliance & evidence report."""
    ps = evidence["project_summary"]
    mig = evidence["migration_summary"]
    chain = evidence["audit_chain_integrity"]
    comp = evidence["source_to_target_traceability"]["completeness"]
    states_badges = " ".join(
        f"<span class='badge'>{html.escape(str(s))}</span>" for s in ps.get("distinct_lifecycle_states", [])
    )

    art_rows = "".join(
        f"<tr><td>{html.escape(a['relative_path'])}</td><td>{html.escape(a['compile_status'])}</td>"
        f"<td>{html.escape(a['approval_status'])}</td><td><code>{html.escape(a['sha256'][:16])}...</code></td></tr>"
        for a in evidence["generated_artifact_manifest"]
    )
    ver_rows = "".join(
        f"<tr><td>{html.escape(v['verification_id'])}</td><td>{html.escape(v['run_status'])}</td>"
        f"<td>{html.escape(v['verdict'])}</td><td>{v['passed_cases']}/{v['cases_executed']}</td><td>{v['failed_cases']}</td></tr>"
        for v in evidence["differential_verification_results"]
    )
    ev_rows = "".join(
        f"<tr><td>{ev['sequence_number']}</td><td>{html.escape(ev['event_type'])}</td>"
        f"<td>{html.escape(str(ev.get('actor_role') or 'system'))}</td><td>{html.escape(ev['outcome'])}</td>"
        f"<td><code>{html.escape((ev.get('event_hash') or '')[:16])}...</code></td></tr>"
        for ev in evidence["audit_event_history"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>LEGACYX Evidence Report — {html.escape(ps['name'])}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 24px; color: #111827; }}
  h1, h2 {{ border-bottom: 1px solid #e5e7eb; padding-bottom: 6px; }}
  .badge {{ display: inline-block; padding: 3px 8px; border-radius: 4px; background: #e0f2fe; color: #0369a1; font-size: 12px; font-weight: 600; margin-right: 4px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 12px 0 24px; font-size: 13px; }}
  th, td {{ border: 1px solid #d1d5db; padding: 6px 8px; text-align: left; }}
  th {{ background: #f3f4f6; }}
  code {{ font-family: ui-monospace, monospace; background: #f3f4f6; padding: 1px 4px; }}
</style>
</head>
<body>
  <h1>LEGACYX Modernization Evidence Report</h1>
  <p><strong>Project:</strong> {html.escape(ps['name'])} (<code>{html.escape(ps['project_id'])}</code>)</p>
  <p><strong>Selected Migration:</strong> {html.escape(str(mig.get('version_tag') or 'NONE'))}</p>
  <p><strong>Distinct Lifecycle States:</strong> {states_badges}</p>
  <p><strong>Traceability Coverage:</strong> COBOL Statements {comp['cobol_coverage_pct']}% | Business Rules {comp['rule_coverage_pct']}%</p>
  <p><strong>Audit Chain Integrity:</strong> {html.escape(chain['status'])} ({chain['verified_events']}/{chain['total_events']} verified)</p>

  <h2>Generated Artifact Manifest</h2>
  <table><thead><tr><th>Path</th><th>Compilation</th><th>Approval</th><th>SHA-256</th></tr></thead><tbody>{art_rows}</tbody></table>

  <h2>Differential Verification Runs</h2>
  <table><thead><tr><th>Verification ID</th><th>Run Status</th><th>Verdict</th><th>Passed / Executed</th><th>Failed</th></tr></thead><tbody>{ver_rows}</tbody></table>

  <h2>Append-Only Hash-Chained Audit Ledger</h2>
  <table><thead><tr><th>Seq</th><th>Event Type</th><th>Actor Role</th><th>Outcome</th><th>Event Hash</th></tr></thead><tbody>{ev_rows}</tbody></table>
</body>
</html>
"""


def build_evidence_zip_bundle(
    db: Session,
    *,
    project: Project,
    migration_id: uuid.UUID | None = None,
) -> tuple[bytes, dict[str, str], dict[str, Any]]:
    """Build ZIP containing evidence_report.json, evidence_report.html, manifest.json, SHA256SUMS.txt."""
    evidence = build_evidence_json(db, project=project, migration_id=migration_id)
    json_bytes = json.dumps(evidence, indent=2, default=str).encode("utf-8")
    html_bytes = render_evidence_html(evidence).encode("utf-8")

    files_map = {
        "evidence_report.json": json_bytes,
        "evidence_report.html": html_bytes,
    }
    checksums = {name: hashlib.sha256(data).hexdigest() for name, data in files_map.items()}
    manifest = {
        "manifest_version": "1.0.0",
        "project_id": str(project.id),
        "project_name": project.name,
        "exported_at": evidence["exported_at"],
        "distinct_lifecycle_states": evidence["project_summary"]["distinct_lifecycle_states"],
        "files": [
            {"filename": name, "sha256": checksums[name], "size_bytes": len(data)}
            for name, data in files_map.items()
        ],
    }
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
    checksums["manifest.json"] = hashlib.sha256(manifest_bytes).hexdigest()
    sha_lines = "\n".join(f"{checksums[fn]}  {fn}" for fn in sorted(checksums.keys())) + "\n"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("evidence_report.json", json_bytes)
        zf.writestr("evidence_report.html", html_bytes)
        zf.writestr("manifest.json", manifest_bytes)
        zf.writestr("SHA256SUMS.txt", sha_lines.encode("utf-8"))

    return buf.getvalue(), checksums, evidence
