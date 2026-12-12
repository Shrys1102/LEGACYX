"""Failure Diagnosis Engine (Phase 9) — Deterministic + Structured AI Hypothesis."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.agents.llm_provider import LLMProvider, LLMProviderError, NoOpLLMProvider
from app.equivalence.comparator import TestComparisonVerdict
from app.migration.java_generator import MigrationTraceabilityEntry
from app.testing.generator import GeneratedTestCase

DiagnosisCategory = Literal[
    "DECIMAL_ROUNDING_MISMATCH",
    "TRUNCATION_DIFF",
    "INCORRECT_TYPE_MAPPING",
    "INCORRECT_CONDITION",
    "MISSING_INITIALIZATION",
    "INCORRECT_LOOP_BOUNDS",
    "UNSUPPORTED_COBOL_SEMANTICS",
    "INCORRECT_INPUT_CONVERSION",
    "STRING_PADDING_DIFF",
    "EXIT_CODE_MISMATCH",
    "EXECUTION_OR_COMPILATION_FAILURE",
]


class FailureDiagnosisReport(BaseModel):
    """Structured diagnostic hypothesis linked to COBOL/Java source lines — never mutates code."""

    test_id: str
    program_id: str
    likely_category: DiagnosisCategory
    confidence: float = Field(ge=0.0, le=1.0)
    root_cause_hypothesis: str
    evidence_summary: str
    is_hypothesis: bool = True
    auto_applied: bool = False
    generation_mode: Literal["DETERMINISTIC_HEURISTIC", "AI_STRUCTURED"]
    cobol_source_refs: list[str] = Field(default_factory=list)
    java_traceability_refs: list[dict[str, Any]] = Field(default_factory=list)
    related_rule_ids: list[str] = Field(default_factory=list)
    suggested_review_action: str


class _AIDiagnosisSchema(BaseModel):
    likely_category: DiagnosisCategory
    confidence: float = Field(ge=0.0, le=1.0)
    root_cause_hypothesis: str = Field(min_length=10, max_length=600)
    suggested_review_action: str = Field(min_length=10, max_length=400)


class FailureDiagnosisEngine:
    """Produces explainable, source-traceable hypotheses for failed or inconclusive runs."""

    def diagnose(
        self,
        *,
        test_case: GeneratedTestCase,
        verdict: TestComparisonVerdict,
        traceability: list[MigrationTraceabilityEntry],
        llm_provider: LLMProvider | None = None,
    ) -> FailureDiagnosisReport | None:
        if verdict.outcome == "EQUIVALENT":
            return None

        prog_traces = [t for t in traceability if t.program_id == test_case.program_id]
        if test_case.related_rule_ids:
            rule_traces = [
                t for t in prog_traces
                if any(rid in t.business_rule_ids for rid in test_case.related_rule_ids)
            ]
            if rule_traces:
                prog_traces = rule_traces

        java_refs = [
            {
                "trace_id": t.trace_id,
                "generated_file": t.generated_file,
                "target_method": t.target_method,
                "target_lines": f"{t.target_start_line}-{t.target_end_line}",
                "cobol_file": t.original_file,
                "cobol_lines": f"{t.original_start_line}-{t.original_end_line}",
                "ir_node_id": t.ir_node_id,
            }
            for t in prog_traces[:5]
        ]
        cobol_refs = list(
            dict.fromkeys(
                test_case.source_references
                + [f"{t.original_file}:{t.original_start_line}" for t in prog_traces[:5]]
            )
        )

        # Deterministic root-cause classification
        likely_cat: DiagnosisCategory = "INCORRECT_CONDITION"
        confidence = 0.72
        hypothesis = verdict.summary
        action = "Inspect linked COBOL statement and Java BigDecimal/control-flow emission."

        cats = set(verdict.mismatch_categories)
        if verdict.inconclusive_reason:
            likely_cat = "EXECUTION_OR_COMPILATION_FAILURE"
            confidence = 0.95
            hypothesis = f"Run could not complete cleanly ({verdict.inconclusive_reason}): {verdict.summary}"
            action = "Verify sandbox compiler tooling and inspect compiler stdout/stderr diagnostics."
        elif "DECIMAL_ROUNDING_MISMATCH" in cats:
            likely_cat = "DECIMAL_ROUNDING_MISMATCH"
            confidence = 0.9
            hypothesis = (
                "Generated Java rounding/scale likely differs from COBOL ROUNDED (HALF_UP) vs default "
                "COBOL truncation (RoundingMode.DOWN)."
            )
            action = "Check CobolDecimal.assign(..., rounded) flag on COMPUTE/ADD/MULTIPLY/DIVIDE receiver."
        elif "TRUNCATION_DIFF" in cats:
            likely_cat = "TRUNCATION_DIFF"
            confidence = 0.85
            hypothesis = "Fixed-point digit capacity or fractional scale truncation diverged between COBOL PIC and Java."
            action = "Verify PIC digit count, scale, signedness, and overflow truncation semantics."
        elif "STRING_PADDING_DIFF" in cats:
            likely_cat = "STRING_PADDING_DIFF"
            confidence = 0.88
            hypothesis = "Alphanumeric fixed-width trailing space padding (PIC X(n)) differs from Java string emission."
            action = "Inspect CobolString.fixedWidth(...) length and String concatenation behavior."
        elif "EXIT_CODE_MISMATCH" in cats or "RUNTIME_EXCEPTION" in cats:
            likely_cat = "UNSUPPORTED_COBOL_SEMANTICS" if any(t.transformation_method == "UNSUPPORTED_STUB" for t in prog_traces) else "EXIT_CODE_MISMATCH"
            confidence = 0.88
            hypothesis = "Java threw an exception (e.g. UnsupportedOperationException stub or NPE) or returned a different exit code."
            action = "Check for unmigrated constructs/runtime errors at linked Java lines."
        elif test_case.category == "LOOP_BOUNDARY":
            likely_cat = "INCORRECT_LOOP_BOUNDS"
            confidence = 0.8
            hypothesis = "PERFORM UNTIL / VARYING termination boundary or TEST AFTER evaluation differed."
            action = "Inspect Java while/do-while loop condition relative to COBOL PERFORM header."

        failed_diffs = [
            f"{c.field_or_channel}: COBOL={c.cobol_value} vs Java={c.java_value} ({c.difference})"
            for c in verdict.comparisons
            if not c.passed
        ]
        evidence_str = "; ".join(failed_diffs[:4]) or verdict.summary

        # Optional structured LLM refinement
        if llm_provider and not isinstance(llm_provider, NoOpLLMProvider) and llm_provider.is_available():
            try:
                ai_res = llm_provider.complete_structured(
                    system_prompt=(
                        "You are a LEGACYX COBOL-to-Java verification diagnostician. "
                        "Provide a hypothesis only; never claim certainty or emit automated code edits."
                    ),
                    user_prompt=(
                        f"Test {test_case.test_id} ({test_case.category}) for {test_case.program_id}\n"
                        f"Inputs: {test_case.input_values}\n"
                        f"Mismatches: {evidence_str}\n"
                        f"Traceability: {java_refs}"
                    ),
                    response_model=_AIDiagnosisSchema,
                )
                return FailureDiagnosisReport(
                    test_id=test_case.test_id,
                    program_id=test_case.program_id,
                    likely_category=ai_res.parsed.likely_category,
                    confidence=ai_res.parsed.confidence,
                    root_cause_hypothesis=ai_res.parsed.root_cause_hypothesis,
                    evidence_summary=evidence_str,
                    is_hypothesis=True,
                    auto_applied=False,
                    generation_mode="AI_STRUCTURED",
                    cobol_source_refs=cobol_refs,
                    java_traceability_refs=java_refs,
                    related_rule_ids=test_case.related_rule_ids,
                    suggested_review_action=ai_res.parsed.suggested_review_action,
                )
            except LLMProviderError:
                pass

        return FailureDiagnosisReport(
            test_id=test_case.test_id,
            program_id=test_case.program_id,
            likely_category=likely_cat,
            confidence=confidence,
            root_cause_hypothesis=hypothesis,
            evidence_summary=evidence_str,
            is_hypothesis=True,
            auto_applied=False,
            generation_mode="DETERMINISTIC_HEURISTIC",
            cobol_source_refs=cobol_refs,
            java_traceability_refs=java_refs,
            related_rule_ids=test_case.related_rule_ids,
            suggested_review_action=action,
        )
