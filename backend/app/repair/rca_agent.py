"""Provider-Independent AI Root Cause Analysis Agent (M6 Phase 2)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.llm_provider import LLMProvider, LLMProviderError, NoOpLLMProvider
from app.business_rules.schemas import BusinessRuleSchema
from app.repair.failure_analyzer import StructuredFailureAnalysis


class RootCauseAnalysisOutput(BaseModel):
    """Pydantic-validated structured RCA output — treats AI hypotheses as untrusted until verified."""

    failure_summary: str = Field(min_length=5, max_length=600)
    suspected_root_cause: str = Field(min_length=5, max_length=800)
    supporting_evidence: list[str] = Field(default_factory=list)
    affected_source_statements: list[str] = Field(default_factory=list)
    affected_java_statements: list[str] = Field(default_factory=list)
    proposed_correction: str = Field(min_length=5, max_length=800)
    expected_behavioral_impact: str = Field(min_length=5, max_length=500)
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_methodology: str
    required_regression_tests: list[str] = Field(default_factory=list)
    human_review_required: bool = True
    is_confirmed: bool = False
    generation_mode: Literal["DETERMINISTIC_RCA", "AI_HYPOTHESIS"]
    target_file_hint: str | None = None
    search_snippet: str | None = None
    replace_snippet: str | None = None


class _LLMRCASchema(BaseModel):
    failure_summary: str = Field(min_length=5, max_length=500)
    suspected_root_cause: str = Field(min_length=5, max_length=700)
    supporting_evidence: list[str] = Field(default_factory=list, max_length=8)
    proposed_correction: str = Field(min_length=5, max_length=700)
    expected_behavioral_impact: str = Field(min_length=5, max_length=400)
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    confidence: float = Field(ge=0.0, le=1.0)
    required_regression_tests: list[str] = Field(default_factory=list, max_length=10)
    search_snippet: str | None = None
    replace_snippet: str | None = None


_ASSIGN_ROUNDED_RE = re.compile(
    r"(CobolDecimal\.assign\s*\(.*,\s*\d+\s*,\s*\d+\s*,\s*(?:true|false)\s*,\s*)(false|true)(\s*,\s*[^;]+\);)"
)


def _norm_ident(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _select_rounding_patch_line(
    failure: StructuredFailureAnalysis,
    *,
    want_current_flag: str,
) -> tuple[str, str] | tuple[None, None]:
    """Select the exact CobolDecimal.assign line matching COBOL ROUNDED metadata and toggle its 5th (rounded) flag."""
    new_flag = "true" if want_current_flag == "false" else "false"
    preferred_locs: set[str] = set()
    preferred_targets: set[str] = set()
    for stmt_txt in failure.cobol_statements:
        if "[ROUNDED" in stmt_txt or "ROUNDED" in stmt_txt.upper():
            loc_m = re.match(r"^([^:\s]+:\d+):", stmt_txt)
            if loc_m:
                preferred_locs.add(loc_m.group(1).lower())
            tgt_m = re.search(r"targets=([^\]\s]+)", stmt_txt)
            if tgt_m:
                for t in tgt_m.group(1).split(","):
                    if t.strip():
                        preferred_targets.add(_norm_ident(t.strip()))
            comp_m = re.search(r"\b([A-Z][A-Z0-9-]+)\s+ROUNDED\b", stmt_txt, re.IGNORECASE)
            if comp_m:
                preferred_targets.add(_norm_ident(comp_m.group(1)))

    candidates: list[tuple[int, str, str]] = []
    stmts = failure.java_statements
    for idx, line in enumerate(stmts):
        if "CobolDecimal.assign" not in line or ": " not in line:
            continue
        raw_line = line.split(": ", 1)[1]
        m = _ASSIGN_ROUNDED_RE.search(raw_line)
        if not m or m.group(2) != want_current_flag:
            continue
        score = 0
        lhs_m = re.match(r"\s*(?:state\.)?([A-Za-z0-9_]+)\s*=", raw_line)
        if lhs_m and _norm_ident(lhs_m.group(1)) in preferred_targets:
            score += 4
        prev_line = stmts[idx - 1].lower() if idx > 0 else ""
        if any(loc in prev_line for loc in preferred_locs):
            score += 8
        if any(_norm_ident(t) in _norm_ident(raw_line) for t in preferred_targets):
            score += 2
        patched = _ASSIGN_ROUNDED_RE.sub(lambda gm: f"{gm.group(1)}{new_flag}{gm.group(3)}", raw_line, count=1)
        candidates.append((score, raw_line, patched))

    if not candidates:
        return None, None
    candidates.sort(key=lambda item: item[0], reverse=True)
    _, orig, rep = candidates[0]
    return orig, rep


class RootCauseAgent:
    """Produces structured Root Cause Analysis strictly bounded to provided M5/M4 evidence."""

    def analyze(
        self,
        *,
        failure: StructuredFailureAnalysis,
        rules: list[BusinessRuleSchema],
        llm_provider: LLMProvider | None = None,
    ) -> RootCauseAnalysisOutput:
        target_file = (
            failure.generated_java_refs[0]["generated_file"]
            if failure.generated_java_refs
            else None
        )

        # Insufficient evidence -> never fabricate a cause or code change
        if failure.diagnosis_status == "INSUFFICIENT_EVIDENCE":
            return RootCauseAnalysisOutput(
                failure_summary=f"Test {failure.failed_test_code} failed without sufficient observable diagnostics.",
                suspected_root_cause="Insufficient output/stderr evidence to isolate an exact COBOL-to-Java root cause.",
                supporting_evidence=failure.evidence_notes or ["No channel diffs or compiler diagnostics captured."],
                affected_source_statements=failure.cobol_statements,
                affected_java_statements=failure.java_statements,
                proposed_correction="No automated code change proposed. Inspect container logs and harness inputs manually.",
                expected_behavioral_impact="No behavioral change until missing execution telemetry is captured.",
                risk_level="HIGH",
                confidence=0.1,
                confidence_methodology="Abstained due to missing differential output or stderr evidence.",
                required_regression_tests=[failure.failed_test_code],
                human_review_required=True,
                is_confirmed=False,
                generation_mode="DETERMINISTIC_RCA",
                target_file_hint=target_file,
            )

        # Deterministic RCA & safe snippet proposal for common verifiable COBOL->Java defects
        search_snip: str | None = None
        replace_snip: str | None = None
        proposed = "Inspect linked Java method and align semantics with COBOL source statement."
        impact = f"Aligns {failure.program_id} observable output with COBOL baseline for {failure.failed_test_code}."
        risk: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
        conf = 0.85
        conf_method = "Deterministic mismatch-pattern rule anchored to M5 Decimal comparison + M4 line traceability."
        summary = f"{failure.failure_category} on {failure.program_id} vector {failure.failed_test_code}."
        root_cause = "; ".join(failure.evidence_notes[:2]) or summary

        if failure.failure_category == "ROUNDING_MISMATCH":
            risk = "LOW"
            conf = 0.92
            s_snip, r_snip = _select_rounding_patch_line(failure, want_current_flag="false")
            if s_snip and r_snip:
                search_snip = s_snip
                replace_snip = r_snip
                proposed = "Switch CobolDecimal.assign rounding flag (5th arg) from false (DOWN) to true (HALF_UP) for ROUNDED receiver."
                root_cause = "COBOL ROUNDED semantics (RoundingMode.HALF_UP) vs Java default truncation (rounded=false) caused 0.01 ULPs divergence."
            else:
                s_snip, r_snip = _select_rounding_patch_line(failure, want_current_flag="true")
                if s_snip and r_snip:
                    search_snip = s_snip
                    replace_snip = r_snip
                    proposed = "Switch CobolDecimal.assign rounding flag (5th arg) from true (HALF_UP) to false (DOWN) for non-ROUNDED receiver."
                    root_cause = "COBOL non-ROUNDED statement truncates excess digits (DOWN), whereas generated Java applied HALF_UP rounding."
        elif failure.failure_category in ("TRUNCATION_MISMATCH", "DECIMAL_PRECISION_MISMATCH"):
            risk = "MEDIUM"
            proposed = "Review PIC digit count/scale parameters in CobolDecimal.assign(...) and intermediate precision."
        elif failure.failure_category == "UNSUPPORTED_COBOL_CONSTRUCT":
            risk = "HIGH"
            conf = 0.95
            proposed = "Replace UnsupportedOperationException stub via Dependency Modernization Adapter (SQL/CICS/File) rather than inline edit."

        # Optional structured LLM enrichment (only scoped context, output treated strictly as untrusted hypothesis)
        llm = llm_provider or NoOpLLMProvider()
        if not isinstance(llm, NoOpLLMProvider) and llm.is_available():
            rule_ctx = [
                {"code": r.rule_code, "desc": r.natural_language_description, "expr": r.formal_expression.raw_expression}
                for r in rules
                if r.rule_code in failure.business_rule_ids
            ]
            try:
                ai_res = llm.complete_structured(
                    system_prompt=(
                        "You are the LEGACYX Root Cause Analysis Agent. Analyze ONLY the supplied failure evidence, "
                        "COBOL/Java statements, and business rules. Return structured JSON. "
                        "Treat root causes as hypotheses until regression verified."
                    ),
                    user_prompt=(
                        f"Category: {failure.failure_category}\n"
                        f"Test Input: {failure.test_input}\n"
                        f"Evidence: {failure.evidence_notes}\n"
                        f"COBOL Statements: {failure.cobol_statements}\n"
                        f"Java Statements: {failure.java_statements}\n"
                        f"Rules: {rule_ctx}\n"
                        f"Diagnostics: {failure.compiler_or_runtime_diagnostics}"
                    ),
                    response_model=_LLMRCASchema,
                )
                return RootCauseAnalysisOutput(
                    failure_summary=ai_res.parsed.failure_summary,
                    suspected_root_cause=ai_res.parsed.suspected_root_cause,
                    supporting_evidence=ai_res.parsed.supporting_evidence or failure.evidence_notes,
                    affected_source_statements=failure.cobol_statements,
                    affected_java_statements=failure.java_statements,
                    proposed_correction=ai_res.parsed.proposed_correction,
                    expected_behavioral_impact=ai_res.parsed.expected_behavioral_impact,
                    risk_level=ai_res.parsed.risk_level,
                    confidence=ai_res.parsed.confidence,
                    confidence_methodology=f"Structured LLM ({ai_res.provider}/{ai_res.model}) grounded in M5 diff & M4 traceability; untrusted until regression verified.",
                    required_regression_tests=ai_res.parsed.required_regression_tests or [failure.failed_test_code],
                    human_review_required=True,
                    is_confirmed=False,
                    generation_mode="AI_HYPOTHESIS",
                    target_file_hint=target_file,
                    search_snippet=ai_res.parsed.search_snippet or search_snip,
                    replace_snippet=ai_res.parsed.replace_snippet or replace_snip,
                )
            except LLMProviderError:
                pass

        return RootCauseAnalysisOutput(
            failure_summary=summary,
            suspected_root_cause=root_cause,
            supporting_evidence=failure.evidence_notes,
            affected_source_statements=failure.cobol_statements,
            affected_java_statements=failure.java_statements,
            proposed_correction=proposed,
            expected_behavioral_impact=impact,
            risk_level=risk,
            confidence=conf,
            confidence_methodology=conf_method,
            required_regression_tests=[failure.failed_test_code],
            human_review_required=True,
            is_confirmed=False,
            generation_mode="DETERMINISTIC_RCA",
            target_file_hint=target_file,
            search_snippet=search_snip,
            replace_snippet=replace_snip,
        )
