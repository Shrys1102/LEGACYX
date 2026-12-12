"""Unit tests for M6 Self-Healing Engine (Analysis, RCA, Patch Security, Regression) & Dependency Adapters."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import pytest

from app.analyzer.orchestrator import ProjectSourceInput, analyze_cobol_project
from app.core.exceptions import LegacyXError
from app.dependencies.modernizer import run_dependency_modernization
from app.ingestion.format_detector import detect_cobol_format
from app.ingestion.service import classify_cobol_source
from app.migration.ir_builder import build_migration_ir
from app.repair.failure_analyzer import FailureAnalysisEngine
from app.repair.orchestrator import evaluate_regression_delta
from app.repair.patch_service import SafePatchService
from app.repair.rca_agent import RootCauseAgent

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "legacy_samples"


def test_failure_analysis_abstains_without_evidence_and_rca_proposes_rounding_fix(tmp_path: Path) -> None:
    svc_file = tmp_path / "PayService.java"
    svc_file.write_text(
        "package com.legacyx.migrated.pay;\n"
        "public class PayService {\n"
        "    void calc() {\n"
        "        state.empGrossPay = CobolDecimal.assign(CobolDecimal.toDecimal(x), 9, 2, false, false, null);\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )

    analyzer = FailureAnalysisEngine()
    mig_ir = build_migration_ir(
        project_id="p1",
        analysis_bundle=analyze_cobol_project(
            sources=[
                ProjectSourceInput(
                    "PAY.cbl",
                    "PROGRAM",
                    True,
                    detect_cobol_format("       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PAY.", "auto").source_format,
                    "abc",
                    "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PAY.\n       PROCEDURE DIVISION.\n       1000-MAIN.\n           STOP RUN.\n",
                )
            ]
        ),
        rules=[],
    )

    # 1. Insufficient evidence -> must abstain, never fabricate cause
    empty_fa = analyzer.analyze_failure(
        verification_id="v1", migration_id="m1", generated_dir=tmp_path, migration_ir=mig_ir, rules=[],
        traceability=[], test_code="TC-1", program_id="PAY", test_category="NORMAL", test_input={},
        related_rule_ids=[], source_references=[], outcome="INCONCLUSIVE", inconclusive_reason=None,
        mismatch_categories=[], comparisons_payload=[], cobol_stdout="", cobol_stderr="", java_stdout="", java_stderr="",
    )
    assert empty_fa.failure_category == "INSUFFICIENT_EVIDENCE"
    assert empty_fa.diagnosis_status == "INSUFFICIENT_EVIDENCE"

    abstain_rca = RootCauseAgent().analyze(failure=empty_fa, rules=[])
    assert abstain_rca.confidence <= 0.2
    assert abstain_rca.search_snippet is None

    # 2. SafePatchService blocks traversal & unsafe float/double code
    patcher = SafePatchService()
    with pytest.raises(LegacyXError) as exc_info:
        patcher.build_patch_proposal(
            authorized_migration_dir=tmp_path,
            target_relative_path="../../secret.java",
            explicit_patched_content="class Bad {}",
        )
    assert exc_info.value.error_code in ("PATH_TRAVERSAL_BLOCKED", "PATH_OUTSIDE_ROOT")

    bad_static = patcher.build_patch_proposal(
        authorized_migration_dir=tmp_path,
        target_relative_path="PayService.java",
        explicit_patched_content="public class PayService { double x = 1.0; }",
    )
    assert bad_static.patch_applicable is False
    assert bad_static.static_validation.is_valid is False

    # 3. Valid patch creates unified diff without mutating original file
    good_patch = patcher.build_patch_proposal(
        authorized_migration_dir=tmp_path,
        target_relative_path="PayService.java",
        search_snippet="false, false, null);",
        replace_snippet="false, true, null);",
    )
    assert good_patch.patch_applicable is True
    assert "-        state.empGrossPay = CobolDecimal.assign(CobolDecimal.toDecimal(x), 9, 2, false, false, null);" in good_patch.unified_diff
    assert "+        state.empGrossPay = CobolDecimal.assign(CobolDecimal.toDecimal(x), 9, 2, false, true, null);" in good_patch.unified_diff
    assert "false, false, null);" in svc_file.read_text(encoding="utf-8")


def test_regression_delta_never_marks_passed_when_tooling_unavailable() -> None:
    unavail = evaluate_regression_delta(
        previous_verification_id="v1", previous_passed=0, previous_failed=1, previous_inconclusive=0,
        new_verification_id="v2", new_passed=0, new_failed=0, new_inconclusive=5,
        new_cases_executed=0, new_verdict="TOOLING_UNAVAILABLE", new_run_status="TOOLING_UNAVAILABLE",
    )
    assert unavail.correction_verified is False
    assert unavail.final_repair_status == "REGRESSION_PENDING"

    verified = evaluate_regression_delta(
        previous_verification_id="v1", previous_passed=3, previous_failed=1, previous_inconclusive=0,
        new_verification_id="v2", new_passed=4, new_failed=0, new_inconclusive=0,
        new_cases_executed=4, new_verdict="VERIFIED_EQUIVALENT", new_run_status="VERIFICATION_COMPLETED",
    )
    assert verified.correction_verified is True
    assert verified.final_repair_status == "REGRESSION_PASSED"


def test_dependency_discovery_and_all_five_adapters_end_to_end(tmp_path: Path) -> None:
    vsam_cbl = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. VSAMTEST.\n"
        "       ENVIRONMENT DIVISION.\n"
        "       INPUT-OUTPUT SECTION.\n"
        "       FILE-CONTROL.\n"
        '           SELECT CUST-VSAM ASSIGN TO "CUST.KSDS"\n'
        "               ORGANIZATION IS INDEXED\n"
        "               ACCESS MODE IS DYNAMIC\n"
        "               RECORD KEY IS CUST-KEY.\n"
        "       DATA DIVISION.\n"
        "       FILE SECTION.\n"
        "       FD  CUST-VSAM.\n"
        "       01  CUST-REC.\n"
        "           05  CUST-KEY PIC X(08).\n"
        "       PROCEDURE DIVISION.\n"
        "       1000-MAIN.\n"
        "           STOP RUN.\n"
    )

    rels = ["payroll/PAYCALC.cbl", "payroll/PAYREC.cpy", "fileio/FILEPROC.cbl", "unsupported/CICSTEST.cbl"]
    sources: list[ProjectSourceInput] = []
    texts: dict[str, str] = {}
    for rel in rels:
        raw = (SAMPLES_DIR / rel).read_bytes()
        text = raw.decode("utf-8")
        cls, is_main, _ = classify_cobol_source(rel, text)
        sources.append(ProjectSourceInput(rel, cls, is_main, detect_cobol_format(text, "auto").source_format, hashlib.sha256(raw).hexdigest(), text))
        texts[rel] = text
    sources.append(ProjectSourceInput("vsam/VSAMTEST.cbl", "PROGRAM", True, detect_cobol_format(vsam_cbl, "auto").source_format, "vsamsha", vsam_cbl))
    texts["vsam/VSAMTEST.cbl"] = vsam_cbl

    analysis = analyze_cobol_project(sources=sources, copybook_dirs=["payroll"])
    out_dir = tmp_path / "deps"
    discovered, report = run_dependency_modernization(
        plan_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        analysis_bundle=analysis,
        source_texts_by_file=texts,
        output_dir=out_dir,
    )

    cats = {d.category for d in discovered}
    assert {"COPYBOOK", "SEQUENTIAL_FILE", "INDEXED_FILE_VSAM", "DB2_SQL", "CICS"}.issubset(cats)

    adapter_names = {a.adapter_name for a in report.adapter_runs}
    assert {
        "CopybookAdapter",
        "SequentialFileAdapter",
        "Db2SqlAdapter",
        "VsamAdapter",
        "CicsAdapter",
    }.issubset(adapter_names)

    assert len(report.automatically_migrated) >= 1  # resolved copybook PAYREC
    assert len(report.partially_migrated) >= 1       # FILEPROC sequential files
    assert len(report.requires_human_review) >= 2    # VSAM + DB2_SQL
    assert len(report.unsupported) >= 1              # CICS
    assert len(report.generated_artifacts) >= 5
    for art in report.generated_artifacts:
        assert (out_dir / art.relative_path).is_file()


def test_rca_toggles_fifth_rounded_arg_preserving_signed_and_targets_rounded_stmt() -> None:
    """Ensure RootCauseAgent picks the ROUNDED statement and toggles the 5th (rounded) arg, never the 4th (signed) arg."""
    from app.repair.failure_analyzer import StructuredFailureAnalysis

    fa = StructuredFailureAnalysis(
        verification_id="v1",
        migration_id="m1",
        failed_test_code="TC-0028",
        program_id="PAYCALC",
        test_category="CONDITIONAL_BRANCH",
        test_input={"EMP-HOURS-WORKED": "40.01", "EMP-HOURLY-RATE": "15.17"},
        original_source_refs=["PAYCALC.cbl:15"],
        cobol_statements=[
            "PAYCALC.cbl:15: COMPUTE [ROUNDED targets=WS-OVERTIME-PAY] (COMPUTE WS-OVERTIME-PAY ROUNDED = WS-OVERTIME-HOURS * EMP-HOURLY-RATE * 1.50)",
        ],
        java_statements=[
            "43: // COBOL SUBTRACT (PAYCALC.cbl:12)",
            "44: state.wsOvertimeHours = CobolDecimal.assign(CobolDecimal.toDecimal(x), 5, 2, false, false, null);",
            "47: // COBOL COMPUTE (PAYCALC.cbl:15)",
            "48: state.wsOvertimePay = CobolDecimal.assign(CobolDecimal.toDecimal(y), 9, 2, false, false, null);",
        ],
        original_output="GROSS-PAY=0000607.03",
        generated_output="GROSS-PAY=607.02",
        comparison_differences=[{"difference": "diff=-0.01"}],
        failure_category="ROUNDING_MISMATCH",
        diagnosis_status="CONFIRMED_EVIDENCE",
        evidence_notes=["diff=-0.01"],
    )
    rca = RootCauseAgent().analyze(failure=fa, rules=[])
    assert rca.search_snippet == "state.wsOvertimePay = CobolDecimal.assign(CobolDecimal.toDecimal(y), 9, 2, false, false, null);"
    assert rca.replace_snippet == "state.wsOvertimePay = CobolDecimal.assign(CobolDecimal.toDecimal(y), 9, 2, false, true, null);"
