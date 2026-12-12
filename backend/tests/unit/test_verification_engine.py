"""Unit tests for M5 Test Generation, Input/Output Normalization, Semantic Comparison, Diagnosis & Regression."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from app.agents.llm_provider import LLMProvider, StructuredLLMResult
from app.analyzer.orchestrator import ProjectSourceInput, analyze_cobol_project
from app.business_rules.orchestrator import run_rule_extraction
from app.equivalence.comparator import SemanticComparisonEngine
from app.equivalence.diagnosis import FailureDiagnosisEngine
from app.equivalence.input_normalizer import InputNormalizationService
from app.equivalence.output_normalizer import NormalizationPolicy
from app.equivalence.regression import RegressionTestManager
from app.equivalence.runners import SandboxExecutionResult
from app.ingestion.format_detector import detect_cobol_format
from app.ingestion.service import classify_cobol_source
from app.migration.ir_builder import build_migration_ir
from app.migration.java_generator import MigrationTraceabilityEntry
from app.testing.generator import TestCaseGenerator
from app.testing.registry import TestFixtureRegistry

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "legacy_samples"


class _MockAITestSuggester(LLMProvider):
    provider_name = "mock-test-ai"
    model_name = "mock-1"

    def is_available(self) -> bool:
        return True

    def complete_structured(self, *, system_prompt, user_prompt, response_model, timeout_seconds=20, max_retries=2):
        # Proposes 1 valid variable case and 1 hallucinated variable case (must be rejected)
        if "cases" in response_model.model_fields:
            parsed = response_model.model_validate(
                {
                    "cases": [
                        {
                            "title": "Exact 40.00 boundary overtime split",
                            "category": "BOUNDARY",
                            "input_values": {"EMP-HOURS-WORKED": "40.00", "EMP-HOURLY-RATE": "25.50"},
                            "is_intentionally_invalid": False,
                            "expected_behavior": "Zero overtime at exact 40.00 boundary.",
                            "related_rule_ids": [],
                        },
                        {
                            "title": "Hallucinated non-existent variable probe",
                            "category": "INVALID_INPUT",
                            "input_values": {"DOES-NOT-EXIST": "99"},
                            "is_intentionally_invalid": True,
                            "expected_behavior": "Should be rejected by schema guard.",
                            "related_rule_ids": [],
                        },
                    ]
                }
            )
            return StructuredLLMResult(parsed=parsed, provider="mock", model="mock-1", prompt_tokens=10, completion_tokens=10)
        raise AssertionError("Unexpected schema")


def _load_paycalc_ir():
    sources = []
    texts = {}
    hashes = {}
    for rel in ("payroll/PAYCALC.cbl", "payroll/PAYREC.cpy", "loops/LOOPPROC.cbl"):
        raw = (SAMPLES_DIR / rel).read_bytes()
        text = raw.decode("utf-8")
        sha = hashlib.sha256(raw).hexdigest()
        fmt = detect_cobol_format(text, "auto").source_format
        cls, is_main, _ = classify_cobol_source(rel, text)
        sources.append(ProjectSourceInput(rel, cls, is_main, fmt, sha, text))
        texts[rel] = text
        hashes[rel] = sha
    analysis = analyze_cobol_project(sources=sources, copybook_dirs=["payroll"])
    rules = run_rule_extraction(
        project_id=uuid.uuid4(),
        analysis_bundle=analysis,
        source_texts_by_file=texts,
        source_hashes=hashes,
        enable_ai_interpretation=False,
    ).rules
    mig_ir = build_migration_ir(project_id="proj-1", analysis_bundle=analysis, rules=rules)
    return mig_ir, rules


def test_test_generator_covers_boundaries_categories_and_rejects_hallucinated_ai() -> None:
    mig_ir, rules = _load_paycalc_ir()
    suite = TestCaseGenerator().generate_suite(
        migration_id="mig-1",
        project_id="proj-1",
        migration_ir=mig_ir,
        rules=rules,
        llm_provider=_MockAITestSuggester(),
        enable_ai=True,
    )
    cats = set(suite.covered_categories)
    assert {"NORMAL", "ZERO", "MINIMUM", "MAXIMUM", "DECIMAL_PRECISION", "INVALID_INPUT", "OVERFLOW", "LOOP_BOUNDARY"}.issubset(cats)
    assert any(c.is_intentionally_invalid for c in suite.cases)
    assert suite.ai_suggestions_count == 1
    assert suite.ai_suggestions_rejected == 3  # 2 rejected on LOOPPROC + 1 hallucinated var on PAYCALC
    assert len(TestFixtureRegistry.list_fixtures()) >= 2


def test_input_normalization_and_decimal_semantic_comparison() -> None:
    mig_ir, rules = _load_paycalc_ir()
    suite = TestCaseGenerator().generate_suite(
        migration_id="m1",
        project_id="p1",
        migration_ir=mig_ir,
        rules=rules,
        enable_ai=False,
    )
    unit = next(u for u in mig_ir.units if u.program_id == "PAYCALC")
    tc = next(c for c in suite.cases if c.program_id == "PAYCALC")
    norm = InputNormalizationService().normalize(test_case=tc, unit=unit)
    assert norm.cobol_field_overrides
    assert norm.java_field_overrides

    comp = SemanticComparisonEngine()

    # Case A: Leading zeros & trailing COBOL sign match equivalent Java signed Decimal (exact scale)
    c_ok = SandboxExecutionResult(
        runtime_target="COBOL", test_id=tc.test_id, program_id="PAYCALC",
        status="COMPLETED", executed_in_sandbox=True, docker_image="cobol",
        exit_code=0, raw_stdout="GROSS-PAY=001250.50\r\nBAL=42.50-\r\n",
    )
    j_ok = SandboxExecutionResult(
        runtime_target="JAVA", test_id=tc.test_id, program_id="PAYCALC",
        status="COMPLETED", executed_in_sandbox=True, docker_image="java",
        exit_code=0, raw_stdout="GROSS-PAY=1250.50\nBAL=-42.50\n",
    )
    verdict_ok = comp.compare(cobol_exec=c_ok, java_exec=j_ok, policy=NormalizationPolicy(numeric_comparison_mode="EXACT_SCALE"))
    assert verdict_ok.outcome == "EQUIVALENT"

    # Case B: Intentional Java HALF_UP rounding bug vs COBOL truncation (1.25 vs 1.26)
    j_bug = SandboxExecutionResult(
        runtime_target="JAVA", test_id=tc.test_id, program_id="PAYCALC",
        status="COMPLETED", executed_in_sandbox=True, docker_image="java",
        exit_code=0, raw_stdout="GROSS-PAY=1250.51\nBAL=-42.50\n",
    )
    verdict_fail = comp.compare(cobol_exec=c_ok, java_exec=j_bug)
    assert verdict_fail.outcome == "NOT_EQUIVALENT"
    assert "DECIMAL_ROUNDING_MISMATCH" in verdict_fail.mismatch_categories

    diag = FailureDiagnosisEngine().diagnose(
        test_case=tc,
        verdict=verdict_fail,
        traceability=[
            MigrationTraceabilityEntry(
                trace_id="TRC-00001",
                program_id="PAYCALC",
                generated_file="PaycalcService.java",
                target_class="PaycalcService",
                target_method="n1000Main",
                target_start_line=41,
                target_end_line=52,
                original_file="payroll/PAYCALC.cbl",
                original_start_line=11,
                original_end_line=19,
                ir_node_id="STMT-1",
                business_rule_ids=["RULE-1"],
                transformation_method="DETERMINISTIC",
            )
        ],
    )
    assert diag is not None
    assert diag.likely_category == "DECIMAL_ROUNDING_MISMATCH"
    assert diag.is_hypothesis is True
    assert diag.auto_applied is False

    # Case C: Compilation failure MUST be INCONCLUSIVE, never pass or business logic fail
    j_compile_err = SandboxExecutionResult(
        runtime_target="JAVA", test_id=tc.test_id, program_id="PAYCALC",
        status="COMPILATION_FAILED", executed_in_sandbox=True, docker_image="java",
        compile_exit_code=1, compile_stderr="cannot find symbol",
    )
    verdict_inc = comp.compare(cobol_exec=c_ok, java_exec=j_compile_err)
    assert verdict_inc.outcome == "INCONCLUSIVE"
    assert verdict_inc.inconclusive_reason == "JAVA_COMPILATION_FAILED"


def test_regression_manager_prioritizes_failures_then_boundaries() -> None:
    mig_ir, rules = _load_paycalc_ir()
    suite = TestCaseGenerator().generate_suite(
        migration_id="m1", project_id="p1", migration_ir=mig_ir, rules=rules, enable_ai=False
    )
    prev = {suite.cases[2].test_id: "NOT_EQUIVALENT", suite.cases[0].test_id: "EQUIVALENT"}
    plan, ordered = RegressionTestManager().plan_regression(
        migration_run_id="m1",
        current_cases=suite.cases,
        previous_verification_id="v1",
        previous_outcomes_by_test_id=prev,
    )
    assert plan.previously_failing_ids == [suite.cases[2].test_id]
    assert ordered[0].test_id == suite.cases[2].test_id


def test_test_generator_synthesizes_generic_interacting_nonzero_vectors() -> None:
    """Ensure multi-operand formulas never stay trapped in single-variable zero products."""
    generic_cobol = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. TAXCALC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 IN-QTY          PIC 9(03)V99.
       01 IN-UNIT-PRICE   PIC 9(04)V99.
       01 WS-SUBTOTAL     PIC 9(07)V99 VALUE ZERO.
       01 OUT-TOTAL       PIC 9(08)V99 VALUE ZERO.
       PROCEDURE DIVISION.
       0000-MAIN.
           IF IN-QTY > 10.00
               COMPUTE WS-SUBTOTAL = IN-QTY * IN-UNIT-PRICE
               COMPUTE OUT-TOTAL ROUNDED = WS-SUBTOTAL * 0.90
           ELSE
               COMPUTE OUT-TOTAL ROUNDED = IN-QTY * IN-UNIT-PRICE
           END-IF
           DISPLAY "TOTAL=" OUT-TOTAL
           STOP RUN.
"""
    sha = hashlib.sha256(generic_cobol.encode()).hexdigest()
    fmt = detect_cobol_format(generic_cobol, "auto").source_format
    cls, is_main, _ = classify_cobol_source("TAXCALC.cbl", generic_cobol)
    src = ProjectSourceInput("TAXCALC.cbl", cls, is_main, fmt, sha, generic_cobol)
    analysis = analyze_cobol_project(sources=[src])
    rules = run_rule_extraction(
        project_id=uuid.uuid4(),
        analysis_bundle=analysis,
        source_texts_by_file={"TAXCALC.cbl": generic_cobol},
        source_hashes={"TAXCALC.cbl": sha},
        enable_ai_interpretation=False,
    ).rules
    mig_ir = build_migration_ir(project_id="proj-tax", analysis_bundle=analysis, rules=rules)
    suite = TestCaseGenerator().generate_suite(
        migration_id="m-tax",
        project_id="proj-tax",
        migration_ir=mig_ir,
        rules=rules,
        enable_ai=False,
    )
    # Verify non-zero paired vectors exist where BOTH IN-QTY > 10.00 AND IN-UNIT-PRICE > 0 with non-trivial fractions
    above_paired = [
        c for c in suite.cases
        if float(c.input_values.get("IN-QTY", "0") or 0) > 10.0
        and float(c.input_values.get("IN-UNIT-PRICE", "0") or 0) > 0.0
    ]
    assert len(above_paired) >= 2
    assert any(c.generation_rationale for c in suite.cases)
