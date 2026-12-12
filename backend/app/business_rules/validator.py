"""Layer C: Deterministic Rule Validation Engine against Canonical IR and DATA DIVISION."""

from __future__ import annotations

from app.analyzer.ir_schemas import ProgramIR
from app.business_rules.schemas import (
    BusinessRuleSchema,
    ExtractionDiagnostic,
    ExtractionMethod,
    RuleValidationStatus,
)


def validate_extracted_rules(
    *,
    rules: list[BusinessRuleSchema],
    program_irs_by_id: dict[str, ProgramIR],
) -> tuple[list[BusinessRuleSchema], list[ExtractionDiagnostic]]:
    """Validate deterministic rules and AI interpretations against ProgramIR facts."""
    diagnostics: list[ExtractionDiagnostic] = []

    for rule in rules:
        prog_ir = program_irs_by_id.get(rule.program_id)
        if prog_ir is None:
            rule.validation_status = RuleValidationStatus.REQUIRES_REVIEW
            rule.ambiguity_notes.append(f"Program IR '{rule.program_id}' unavailable for verification.")
            continue

        declared_names = {item.name for item in prog_ir.data_items if item.name != "FILLER"}
        for item in prog_ir.data_items:
            for c88 in item.conditions_88:
                declared_names.add(c88.name)

        # 1. Verify source evidence & spans exist
        if not rule.evidence or not rule.source_references:
            rule.validation_status = RuleValidationStatus.REQUIRES_REVIEW
            rule.ambiguity_notes.append("Rule is missing deterministic source evidence.")
            diagnostics.append(
                ExtractionDiagnostic(
                    severity="ERROR",
                    code="MISSING_RULE_EVIDENCE",
                    message=f"Rule {rule.rule_code} lacks source evidence.",
                    rule_code=rule.rule_code,
                )
            )
            continue

        # 2. Verify variable declarations match DATA DIVISION
        undeclared = [
            v.name
            for v in [*rule.input_variables, *rule.output_variables]
            if not v.declared and v.name not in declared_names and v.name != "RETURN-CODE"
        ]
        if undeclared and rule.validation_status == RuleValidationStatus.EXTRACTED:
            rule.validation_status = RuleValidationStatus.REQUIRES_REVIEW
            note = f"Referenced undeclared symbol(s): {', '.join(dict.fromkeys(undeclared))}"
            if note not in rule.ambiguity_notes:
                rule.ambiguity_notes.append(note)

        # 3. Validate AI interpretation claims without allowing AI to overwrite deterministic evidence
        if rule.ai_interpretation is not None:
            if rule.validation_status == RuleValidationStatus.EXTRACTED:
                rule.extraction_method = ExtractionMethod.HYBRID_AI

            ai = rule.ai_interpretation
            if ai.ambiguity_status in ("UNKNOWN", "REQUIRES_REVIEW"):
                if rule.validation_status not in (
                    RuleValidationStatus.UNSUPPORTED,
                    RuleValidationStatus.REJECTED,
                ):
                    rule.validation_status = RuleValidationStatus.REQUIRES_REVIEW
                note = f"AI interpreter flagged ambiguity_status={ai.ambiguity_status}."
                if note not in rule.ambiguity_notes:
                    rule.ambiguity_notes.append(note)

        # 4. Flag unsupported constructs explicitly
        if rule.validation_status == RuleValidationStatus.UNSUPPORTED:
            diagnostics.append(
                ExtractionDiagnostic(
                    severity="WARNING",
                    code="UNSUPPORTED_RULE_CONSTRUCT",
                    message=f"Rule {rule.rule_code} relies on unsupported COBOL construct.",
                    rule_code=rule.rule_code,
                    source_span=rule.source_references[0],
                )
            )

    return rules, diagnostics
