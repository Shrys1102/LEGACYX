"""Structured Failure Analysis Engine (M6 Phase 1) consuming real M5 evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.business_rules.schemas import BusinessRuleSchema
from app.core.security import resolve_within_root
from app.migration.ir import MigrationIR
from app.migration.java_generator import MigrationTraceabilityEntry

FailureCategory = Literal[
    "DECIMAL_PRECISION_MISMATCH",
    "ROUNDING_MISMATCH",
    "TRUNCATION_MISMATCH",
    "INCORRECT_VARIABLE_MAPPING",
    "INCORRECT_ARITHMETIC_TRANSLATION",
    "INCORRECT_CONDITIONAL_LOGIC",
    "INCORRECT_LOOP_BEHAVIOR",
    "MISSING_INITIALIZATION",
    "INCORRECT_INPUT_CONVERSION",
    "UNSUPPORTED_COBOL_CONSTRUCT",
    "FILE_HANDLING_MISMATCH",
    "RUNTIME_EXCEPTION",
    "COMPILATION_ERROR",
    "INSUFFICIENT_EVIDENCE",
]

DiagnosisStatus = Literal[
    "CONFIRMED_EVIDENCE",
    "HYPOTHESIS",
    "INSUFFICIENT_EVIDENCE",
]


class StructuredFailureAnalysis(BaseModel):
    """Evidence-backed failure record synthesized strictly from M5 verification results."""

    verification_id: str
    migration_id: str
    failed_test_code: str
    program_id: str
    test_category: str
    test_input: dict[str, Any] = Field(default_factory=dict)
    original_source_refs: list[str] = Field(default_factory=list)
    generated_java_refs: list[dict[str, Any]] = Field(default_factory=list)
    ir_node_ids: list[str] = Field(default_factory=list)
    business_rule_ids: list[str] = Field(default_factory=list)
    cobol_statements: list[str] = Field(default_factory=list)
    java_statements: list[str] = Field(default_factory=list)
    original_output: str = ""
    generated_output: str = ""
    compiler_or_runtime_diagnostics: str = ""
    comparison_differences: list[dict[str, Any]] = Field(default_factory=list)
    failure_category: FailureCategory
    diagnosis_status: DiagnosisStatus
    evidence_notes: list[str] = Field(default_factory=list)


def _walk_ir_stmts(stmts: list[Any]) -> list[Any]:
    """Flatten nested branch and child statements for IR lookup."""
    ordered: list[Any] = []
    for st in stmts:
        ordered.append(st)
        for br in getattr(st, "branches", []) or []:
            ordered.extend(_walk_ir_stmts(getattr(br, "statements", []) or []))
        children = getattr(st, "children", []) or []
        if children:
            ordered.extend(_walk_ir_stmts(children))
    return ordered


def _extract_java_slice(output_dir: Path, rel_file: str, start_line: int, end_line: int) -> list[str]:
    if not rel_file or not output_dir.exists():
        return []
    try:
        fpath = resolve_within_root(output_dir, rel_file)
    except Exception:
        return []
    if not fpath.is_file():
        return []
    lines = fpath.read_text(encoding="utf-8", errors="replace").splitlines()
    lo = max(0, start_line - 1)
    hi = min(len(lines), max(start_line, end_line) + 1)
    return [f"{i + 1}: {lines[i]}" for i in range(lo, hi)]


def _map_failure_category(
    *,
    outcome: str,
    inconclusive_reason: str | None,
    mismatch_categories: list[str],
    test_category: str,
    cobol_stderr: str,
    java_stderr: str,
    has_evidence: bool,
) -> tuple[FailureCategory, DiagnosisStatus]:
    if not has_evidence:
        return "INSUFFICIENT_EVIDENCE", "INSUFFICIENT_EVIDENCE"

    if inconclusive_reason in ("COBOL_COMPILATION_FAILED", "JAVA_COMPILATION_FAILED"):
        return "COMPILATION_ERROR", "CONFIRMED_EVIDENCE"
    if "RUNTIME_EXCEPTION" in mismatch_categories or (java_stderr and "Exception" in java_stderr):
        if "UnsupportedOperationException" in java_stderr:
            return "UNSUPPORTED_COBOL_CONSTRUCT", "CONFIRMED_EVIDENCE"
        return "RUNTIME_EXCEPTION", "CONFIRMED_EVIDENCE"
    if "DECIMAL_ROUNDING_MISMATCH" in mismatch_categories:
        return "ROUNDING_MISMATCH", "CONFIRMED_EVIDENCE"
    if "TRUNCATION_DIFF" in mismatch_categories:
        return "TRUNCATION_MISMATCH", "CONFIRMED_EVIDENCE"
    if "DECIMAL_SCALE" in mismatch_categories or test_category == "DECIMAL_PRECISION":
        return "DECIMAL_PRECISION_MISMATCH", "CONFIRMED_EVIDENCE"
    if "STRING_PADDING_DIFF" in mismatch_categories:
        return "INCORRECT_VARIABLE_MAPPING", "HYPOTHESIS"
    if "OUTPUT_FILE_MISMATCH" in mismatch_categories:
        return "FILE_HANDLING_MISMATCH", "CONFIRMED_EVIDENCE"
    if test_category == "LOOP_BOUNDARY":
        return "INCORRECT_LOOP_BEHAVIOR", "HYPOTHESIS"
    if test_category in ("CONDITIONAL_BRANCH", "BOUNDARY"):
        return "INCORRECT_CONDITIONAL_LOGIC", "HYPOTHESIS"
    if "CONTROL_FLOW_DIFF" in mismatch_categories or "RECORD_COUNT_MISMATCH" in mismatch_categories:
        return "INCORRECT_CONDITIONAL_LOGIC", "HYPOTHESIS"
    if "EXIT_CODE_MISMATCH" in mismatch_categories:
        return "RUNTIME_EXCEPTION", "HYPOTHESIS"
    return "INCORRECT_ARITHMETIC_TRANSLATION", "HYPOTHESIS"


class FailureAnalysisEngine:
    """Produces strictly evidence-backed failure analysis records from M5 verification data."""

    def analyze_failure(
        self,
        *,
        verification_id: str,
        migration_id: str,
        generated_dir: Path,
        migration_ir: MigrationIR,
        rules: list[BusinessRuleSchema],
        traceability: list[MigrationTraceabilityEntry],
        test_code: str,
        program_id: str,
        test_category: str,
        test_input: dict[str, Any],
        related_rule_ids: list[str],
        source_references: list[str],
        outcome: str,
        inconclusive_reason: str | None,
        mismatch_categories: list[str],
        comparisons_payload: list[dict[str, Any]],
        cobol_stdout: str,
        cobol_stderr: str,
        java_stdout: str,
        java_stderr: str,
    ) -> StructuredFailureAnalysis:
        failed_diffs = [c for c in comparisons_payload if not c.get("passed", True)]
        prog_traces = [t for t in traceability if t.program_id == program_id]
        if related_rule_ids:
            matching_rule_traces = [
                t for t in prog_traces if any(rid in t.business_rule_ids for rid in related_rule_ids)
            ]
            if matching_rule_traces:
                prog_traces = matching_rule_traces

        # Anchor statements by failure hint (e.g. ROUNDED or UNSUPPORTED if applicable)
        explicit_rounded_stmts: list[Any] = []
        if "DECIMAL_ROUNDING_MISMATCH" in mismatch_categories:
            rounded_traces = []
            unit = next((u for u in migration_ir.units if u.program_id == program_id), None)
            if unit:
                explicit_rounded_stmts = [
                    s
                    for p in unit.paragraphs
                    for s in _walk_ir_stmts(p.statements)
                    if getattr(s, "rounded", False)
                ]
                explicit_rounded_ids = {s.id for s in explicit_rounded_stmts}
                arith_ids = {
                    s.id
                    for p in unit.paragraphs
                    for s in _walk_ir_stmts(p.statements)
                    if s.statement_type in ("COMPUTE", "ADD", "MULTIPLY", "DIVIDE")
                }
                all_prog_traces = [t for t in traceability if t.program_id == program_id]
                rounded_traces = [t for t in prog_traces if t.ir_node_id in explicit_rounded_ids]
                if not rounded_traces:
                    rounded_traces = [t for t in all_prog_traces if t.ir_node_id in explicit_rounded_ids]
                if not rounded_traces and explicit_rounded_stmts:
                    rounded_lines = {s.source_span.start_line for s in explicit_rounded_stmts}
                    rounded_traces = [
                        t
                        for t in (prog_traces + all_prog_traces)
                        if any(t.original_start_line <= ln <= t.original_end_line for ln in rounded_lines)
                    ]
                if not rounded_traces:
                    rounded_traces = [t for t in prog_traces if t.ir_node_id in arith_ids]
            if rounded_traces:
                prog_traces = list({t.trace_id: t for t in rounded_traces}.values())

        unit = next((u for u in migration_ir.units if u.program_id == program_id), None)
        stmt_by_id = (
            {s.id: s for p in unit.paragraphs for s in _walk_ir_stmts(p.statements)} if unit else {}
        )

        ir_node_ids = [t.ir_node_id for t in prog_traces[:6]]
        rounded_cobol_statements = [
            f"{s.source_span.file}:{s.source_span.start_line}: {s.verb} [ROUNDED targets={','.join(getattr(s, 'targets', []) or [])}] ({s.source_span.source_text or ''})"
            for s in explicit_rounded_stmts
        ]
        trace_cobol_statements = [
            f"{stmt_by_id[nid].source_span.file}:{stmt_by_id[nid].source_span.start_line}: {stmt_by_id[nid].verb} ({stmt_by_id[nid].source_span.source_text or ''})"
            for nid in ir_node_ids
            if nid in stmt_by_id
        ]
        cobol_statements = list(dict.fromkeys(rounded_cobol_statements + trace_cobol_statements))
        java_refs = [
            {
                "trace_id": t.trace_id,
                "generated_file": t.generated_file,
                "target_class": t.target_class,
                "target_method": t.target_method,
                "target_start_line": t.target_start_line,
                "target_end_line": t.target_end_line,
                "ir_node_id": t.ir_node_id,
                "original_file": t.original_file,
                "original_start_line": t.original_start_line,
            }
            for t in prog_traces[:5]
        ]

        java_statements: list[str] = []
        for t in prog_traces[:3]:
            java_statements.extend(
                _extract_java_slice(generated_dir, t.generated_file, t.target_start_line, t.target_end_line)
            )

        cobol_refs = list(
            dict.fromkeys(
                source_references + [f"{t.original_file}:{t.original_start_line}" for t in prog_traces[:5]]
            )
        )
        diag_text = "\n".join(x for x in (cobol_stderr.strip(), java_stderr.strip()) if x)
        has_evidence = bool(failed_diffs or diag_text or inconclusive_reason in ("COBOL_COMPILATION_FAILED", "JAVA_COMPILATION_FAILED"))

        cat, status = _map_failure_category(
            outcome=outcome,
            inconclusive_reason=inconclusive_reason,
            mismatch_categories=mismatch_categories,
            test_category=test_category,
            cobol_stderr=cobol_stderr,
            java_stderr=java_stderr,
            has_evidence=has_evidence,
        )

        notes: list[str] = []
        if not has_evidence:
            notes.append("Insufficient diagnostic evidence recorded on execution channels; cannot fabricate root cause.")
        else:
            for d in failed_diffs[:5]:
                notes.append(
                    f"Channel '{d.get('field_or_channel')}': COBOL={d.get('cobol_value')} vs Java={d.get('java_value')} ({d.get('difference')})"
                )
            if diag_text:
                notes.append(f"Diagnostics: {diag_text[:300]}")

        return StructuredFailureAnalysis(
            verification_id=verification_id,
            migration_id=migration_id,
            failed_test_code=test_code,
            program_id=program_id,
            test_category=test_category,
            test_input=test_input,
            original_source_refs=cobol_refs,
            generated_java_refs=java_refs,
            ir_node_ids=ir_node_ids,
            business_rule_ids=related_rule_ids,
            cobol_statements=cobol_statements,
            java_statements=java_statements,
            original_output=cobol_stdout,
            generated_output=java_stdout,
            compiler_or_runtime_diagnostics=diag_text,
            comparison_differences=failed_diffs,
            failure_category=cat,
            diagnosis_status=status,
            evidence_notes=notes,
        )
