"""Layer A: Deterministic Business Rule Extractor operating strictly on Canonical IR."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.analyzer.ir_schemas import (
    DataItemIR,
    DataTypeCategory,
    ParagraphIR,
    ProgramIR,
    SourceSpan,
    StatementIR,
    SupportClassification,
)
from app.analyzer.semantic_analyzer import ProgramSemanticAnalysis
from app.business_rules.schemas import (
    BusinessRuleSchema,
    ExtractionDiagnostic,
    ExtractionMethod,
    RuleBranchOutcome,
    RuleCategory,
    RuleCondition,
    RuleEvidence,
    RuleExpression,
    RuleValidationStatus,
    RuleVariableRef,
)

_FINANCIAL_TERMS = (
    "SALARY", "PAY", "TAX", "NET", "GROSS", "BONUS", "RATE", "INTEREST",
    "BALANCE", "BAL", "DEPOSIT", "WITHDRAW", "AMT", "AMOUNT", "PRICE",
    "DISCOUNT", "OVERTIME", "DEDUCT", "FEE", "CREDIT", "DEBIT",
)
_ELIGIBILITY_TERMS = ("ELIGIB", "TIER", "STATUS", "GRADE", "QUALIF", "ACTIVE", "AGE")
_ERROR_TERMS = ("ERR", "ERROR", "FAIL", "INVALID", "REJECT", "OVERFLOW", "INSUFFICIENT", "EOF", "END-OF-FILE")
_VALIDATION_TERMS = ("MIN", "MAX", "LIMIT", "VALID", "CHECK", "THRESHOLD", "REORDER", "STOCK", "ON-HAND")

_NEGATION_SWAP = (
    (re.compile(r"\s*>=\s*"), " < "),
    (re.compile(r"\s*<=\s*"), " > "),
    (re.compile(r"\s*>\s*"), " <= "),
    (re.compile(r"\s*<\s*"), " >= "),
    (re.compile(r"\s*=\s*"), " <> "),
)


def negate_condition_text(expr: str) -> str:
    """Deterministically construct the logical complement of a simple comparison."""
    clean = expr.strip()
    if not clean:
        return "ELSE"
    if not any(op in clean.upper() for op in (" AND ", " OR ")):
        for pattern, replacement in _NEGATION_SWAP:
            if pattern.search(clean):
                return pattern.sub(replacement, clean, count=1).strip()
    return f"NOT ({clean})"


def _compute_fingerprint(program_id: str, span: SourceSpan, category: RuleCategory, expr: str) -> str:
    raw = f"{program_id}|{span.file}|{span.start_line}|{span.end_line}|{category.value}|{expr.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class DeterministicExtractionResult:
    rules: list[BusinessRuleSchema] = field(default_factory=list)
    diagnostics: list[ExtractionDiagnostic] = field(default_factory=list)


class DeterministicRuleExtractor:
    """Extracts structured, source-anchored business rules from ProgramIR without an LLM."""

    def extract_for_program(
        self,
        *,
        project_id: uuid.UUID,
        program_ir: ProgramIR,
        semantic: ProgramSemanticAnalysis,
        source_hashes: dict[str, str] | None = None,
        now: datetime | None = None,
    ) -> DeterministicExtractionResult:
        ts = now or datetime.now(timezone.utc)
        hashes = source_hashes or {}
        program_id = program_ir.metadata.program_id
        data_lookup: dict[str, DataItemIR] = {
            item.name: item for item in program_ir.data_items if item.name != "FILLER"
        }
        cond88_parents: dict[str, DataItemIR] = {}
        for item in program_ir.data_items:
            for c88 in item.conditions_88:
                cond88_parents[c88.name] = item

        rules: list[BusinessRuleSchema] = []
        diagnostics: list[ExtractionDiagnostic] = []
        seen_fingerprints: set[str] = set()
        rule_seq = 0

        def _make_var_ref(name: str, role: str) -> RuleVariableRef:
            up = name.upper()
            item = data_lookup.get(up) or cond88_parents.get(up)
            if item is None:
                return RuleVariableRef(name=up, role=role, declared=False)  # type: ignore[arg-type]
            return RuleVariableRef(
                name=up,
                role=role,  # type: ignore[arg-type]
                data_type=item.canonical_type.value,
                pic_raw=item.pic_raw,
                digits=item.digits,
                scale=item.scale,
                signed=item.signed,
                declared=True,
                declaration_span=item.source_span,
            )

        def _infer_category(stmt: StatementIR, inputs: list[str], outputs: list[str], extra_text: str = "") -> RuleCategory:
            all_names = " ".join([*inputs, *outputs, extra_text]).upper()
            is_decimal = any(
                (data_lookup.get(v) and data_lookup[v].canonical_type == DataTypeCategory.NUMERIC_DECIMAL)
                for v in (*inputs, *outputs)
            )
            if stmt.statement_type == "CALL":
                return RuleCategory.INTER_PROGRAM_INTERACTION
            if stmt.statement_type in ("OPEN", "READ", "WRITE", "REWRITE", "CLOSE"):
                return RuleCategory.FILE_PROCESSING
            if stmt.statement_type == "PERFORM" and stmt.loop_spec is not None:
                return RuleCategory.CONTROL_FLOW
            if stmt.statement_type in ("COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
                if is_decimal or any(term in all_names for term in _FINANCIAL_TERMS):
                    return RuleCategory.FINANCIAL
                return RuleCategory.ARITHMETIC
            if stmt.statement_type in ("IF", "EVALUATE"):
                if any(term in all_names for term in _ERROR_TERMS):
                    return RuleCategory.ERROR_HANDLING
                if any(term in all_names for term in _ELIGIBILITY_TERMS):
                    return RuleCategory.ELIGIBILITY
                if any(term in all_names for term in _VALIDATION_TERMS):
                    return RuleCategory.VALIDATION
                if any(term in all_names for term in _FINANCIAL_TERMS):
                    return RuleCategory.FINANCIAL
                return RuleCategory.CONDITIONAL
            if stmt.statement_type in ("MOVE", "INITIALIZE", "STRING", "UNSTRING", "SET"):
                if any(term in all_names for term in _ERROR_TERMS):
                    return RuleCategory.ERROR_HANDLING
                return RuleCategory.DATA_TRANSFORMATION
            return RuleCategory.CONTROL_FLOW

        def _confidence_for(stmt: StatementIR, var_refs: list[RuleVariableRef]) -> tuple[float, str, RuleValidationStatus, list[str]]:
            notes: list[str] = []
            undeclared = [v.name for v in var_refs if not v.declared and v.name not in ("RETURN-CODE",)]
            if stmt.support_status == SupportClassification.UNSUPPORTED:
                notes.append(stmt.support_note or f"{stmt.verb} is unsupported.")
                return (
                    0.40,
                    "Structural completeness=0.40: statement uses an unsupported COBOL construct.",
                    RuleValidationStatus.UNSUPPORTED,
                    notes,
                )
            if semantic.supportability_tier == "SYNTAX_ERROR":
                notes.append("Enclosing program reported parser syntax errors.")
                return (
                    0.50,
                    "Structural completeness=0.50: extracted from a program with syntax diagnostics.",
                    RuleValidationStatus.REQUIRES_REVIEW,
                    notes,
                )
            if stmt.support_status == SupportClassification.PARTIAL:
                notes.append(stmt.support_note or f"{stmt.verb} is partially supported.")
                return (
                    0.75,
                    "Structural completeness=0.75: statement uses a partially supported construct.",
                    RuleValidationStatus.AMBIGUOUS,
                    notes,
                )
            if undeclared:
                notes.append(f"Undeclared identifier(s) referenced: {', '.join(undeclared)}")
                return (
                    0.75,
                    f"Structural completeness=0.75: undeclared identifiers ({', '.join(undeclared)}).",
                    RuleValidationStatus.REQUIRES_REVIEW,
                    notes,
                )
            return (
                1.0,
                "Structural completeness=1.00: deterministic AST/IR extraction with verified DATA DIVISION bindings.",
                RuleValidationStatus.EXTRACTED,
                notes,
            )

        def _register_rule(
            *,
            stmt: StatementIR,
            para: ParagraphIR,
            rule_name: str,
            category: RuleCategory,
            description: str,
            formal_expr: RuleExpression,
            inputs: list[str],
            outputs: list[str],
            conditions: list[RuleCondition],
            branches: list[RuleBranchOutcome] | None = None,
            extra_spans: list[SourceSpan] | None = None,
        ) -> None:
            nonlocal rule_seq
            fp = _compute_fingerprint(program_id, stmt.source_span, category, formal_expr.normalized_expression)
            if fp in seen_fingerprints:
                diagnostics.append(
                    ExtractionDiagnostic(
                        severity="INFO",
                        code="DUPLICATE_RULE_SKIPPED",
                        message=f"Skipped duplicate rule fingerprint for {stmt.verb} at {stmt.source_span.file}:{stmt.source_span.start_line}",
                        source_span=stmt.source_span,
                    )
                )
                return
            seen_fingerprints.add(fp)
            rule_seq += 1

            input_refs = [_make_var_ref(v, "INPUT") for v in dict.fromkeys(inputs)]
            output_refs = [_make_var_ref(v, "OUTPUT") for v in dict.fromkeys(outputs)]
            conf, rationale, status_val, notes = _confidence_for(stmt, [*input_refs, *output_refs])

            all_spans = [stmt.source_span, *(extra_spans or [])]
            evidence_item = RuleEvidence(
                evidence_id=f"EVD-{program_id}-{rule_seq:04d}",
                ir_node_id=stmt.id,
                paragraph_name=para.name,
                verb=stmt.verb,
                original_statement=stmt.source_span.source_text or stmt.verb,
                source_span=stmt.source_span,
                source_file_sha256=hashes.get(stmt.source_span.file),
            )

            rule_code = f"RULE-{program_id}-{rule_seq:04d}"
            rule_uuid = uuid.uuid5(uuid.NAMESPACE_URL, f"legacyx:{project_id}:{fp}")

            rules.append(
                BusinessRuleSchema(
                    rule_id=rule_uuid,
                    rule_code=rule_code,
                    rule_fingerprint=fp,
                    project_id=project_id,
                    program_id=program_id,
                    rule_name=rule_name,
                    rule_category=category,
                    natural_language_description=description,
                    formal_expression=formal_expr,
                    input_variables=input_refs,
                    output_variables=output_refs,
                    conditions=conditions,
                    branches=branches or [],
                    dependencies=[f"PARA:{para.name}"],
                    source_references=all_spans,
                    evidence=[evidence_item],
                    extraction_method=ExtractionMethod.DETERMINISTIC_IR,
                    confidence=conf,
                    confidence_rationale=rationale,
                    validation_status=status_val,
                    ambiguity_notes=notes,
                    created_at=ts,
                    updated_at=ts,
                )
            )

        def _summarize_branch_effects(stmts: list[StatementIR]) -> list[str]:
            effects: list[str] = []
            for s in stmts:
                if s.targets and s.expressions:
                    effects.append(f"{', '.join(s.targets)} = {s.expressions[0].raw_text}")
                elif s.targets:
                    effects.append(f"{s.verb} -> {', '.join(s.targets)}")
                elif s.source_span.source_text:
                    effects.append(s.source_span.source_text)
            return effects

        def _visit_statement(
            stmt: StatementIR,
            para: ParagraphIR,
            cond_stack: list[RuleCondition],
        ) -> None:
            st_type = stmt.statement_type

            # 1. Arithmetic rules
            if st_type in ("COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
                raw_expr = stmt.expressions[0].raw_text if stmt.expressions else (stmt.source_span.source_text or stmt.verb)
                targets = stmt.targets
                reads = [r for r in stmt.reads if r not in targets] if st_type == "COMPUTE" else stmt.reads
                op_map = {
                    "COMPUTE": "COMPUTE_ASSIGNMENT",
                    "ADD": "ADDITION",
                    "SUBTRACT": "SUBTRACTION",
                    "MULTIPLY": "MULTIPLICATION",
                    "DIVIDE": "DIVISION",
                }
                if "*" in raw_expr and st_type == "COMPUTE":
                    op_type = "MULTIPLICATION"
                elif "/" in raw_expr and st_type == "COMPUTE":
                    op_type = "DIVISION"
                else:
                    op_type = op_map[st_type]

                cat = _infer_category(stmt, reads, targets, raw_expr)
                target_label = ", ".join(targets) if targets else "TARGET"
                cond_prefix = (
                    f"When {' AND '.join(c.expression for c in cond_stack)}: "
                    if cond_stack
                    else ""
                )
                _register_rule(
                    stmt=stmt,
                    para=para,
                    rule_name=f"{target_label} {op_type.title().replace('_', ' ')}",
                    category=cat,
                    description=f"{cond_prefix}{stmt.verb} updates {target_label} using expression `{raw_expr}`.",
                    formal_expr=RuleExpression(
                        raw_expression=raw_expr,
                        operation_type=op_type,
                        normalized_expression=f"{target_label} = {raw_expr}" if st_type == "COMPUTE" else raw_expr,
                        identifiers=list(dict.fromkeys([*reads, *targets])),
                        literals=stmt.expressions[0].literals if stmt.expressions else [],
                    ),
                    inputs=reads,
                    outputs=targets,
                    conditions=list(cond_stack),
                )
                return

            # 2. Conditional IF / ELSE with paired Branch 1 & Branch 2
            if st_type == "IF":
                cond_text = stmt.condition.raw_text if stmt.condition else "CONDITION"
                cond_idents = stmt.condition.identifiers if stmt.condition else []
                branch_outcomes: list[RuleBranchOutcome] = []
                all_outputs: list[str] = []
                all_inputs = list(cond_idents)

                for br in stmt.branches:
                    is_else = br.kind == "ELSE"
                    br_cond_text = negate_condition_text(cond_text) if is_else else cond_text
                    br_cond = RuleCondition(
                        expression=br_cond_text,
                        polarity="NEGATED" if is_else else "POSITIVE",
                        nesting_depth=len(cond_stack),
                        identifiers=cond_idents,
                        source_span=stmt.source_span,
                    )
                    effects = _summarize_branch_effects(br.statements)
                    for bs in br.statements:
                        all_outputs.extend(bs.targets)
                        all_inputs.extend(bs.reads)

                    branch_outcomes.append(
                        RuleBranchOutcome(
                            branch_label="Branch 2 (ELSE)" if is_else else "Branch 1 (THEN)",
                            condition=br_cond,
                            assignments=effects,
                            statement_ids=[bs.id for bs in br.statements],
                            source_span=br.source_span or stmt.source_span,
                        )
                    )

                cat = _infer_category(stmt, all_inputs, all_outputs, cond_text)
                branch_summary = "; ".join(
                    f"{b.branch_label}: {b.condition.expression} -> {', '.join(b.assignments) or 'nested block'}"
                    for b in branch_outcomes
                )
                _register_rule(
                    stmt=stmt,
                    para=para,
                    rule_name=f"Conditional Rule ({cond_text[:48]})",
                    category=cat,
                    description=f"Evaluates `{cond_text}` with {len(branch_outcomes)} branch(es): {branch_summary}.",
                    formal_expr=RuleExpression(
                        raw_expression=cond_text,
                        operation_type="CONDITIONAL_BRANCH",
                        normalized_expression=cond_text,
                        identifiers=cond_idents,
                        literals=stmt.condition.literals if stmt.condition else [],
                    ),
                    inputs=all_inputs,
                    outputs=all_outputs,
                    conditions=[
                        *cond_stack,
                        RuleCondition(
                            expression=cond_text,
                            polarity="POSITIVE",
                            nesting_depth=len(cond_stack),
                            identifiers=cond_idents,
                            source_span=stmt.source_span,
                        ),
                    ],
                    branches=branch_outcomes,
                )

                # Recurse into THEN and ELSE preserving exact nesting condition stack
                for br in stmt.branches:
                    is_else = br.kind == "ELSE"
                    nested_cond = RuleCondition(
                        expression=negate_condition_text(cond_text) if is_else else cond_text,
                        polarity="NEGATED" if is_else else "POSITIVE",
                        nesting_depth=len(cond_stack),
                        identifiers=cond_idents,
                        source_span=stmt.source_span,
                    )
                    for child in br.statements:
                        _visit_statement(child, para, [*cond_stack, nested_cond])
                return

            # 3. EVALUATE multi-branch rules
            if st_type == "EVALUATE":
                subjects = [e.raw_text for e in stmt.expressions]
                subject_str = ", ".join(subjects) if subjects else "EVALUATE"
                branch_outcomes = []
                all_outputs = []
                all_inputs = list(stmt.reads)

                for idx, br in enumerate(stmt.branches, start=1):
                    arm_expr = br.condition.raw_text if br.condition else br.kind
                    arm_full = f"{subject_str} = {arm_expr}" if br.kind != "WHEN_OTHER" else f"{subject_str} OTHER"
                    br_cond = RuleCondition(
                        expression=arm_full,
                        polarity="DEFAULT_OTHER" if br.kind == "WHEN_OTHER" else "CASE_ARM",
                        nesting_depth=len(cond_stack),
                        identifiers=list(stmt.reads),
                        source_span=br.source_span or stmt.source_span,
                    )
                    effects = _summarize_branch_effects(br.statements)
                    for bs in br.statements:
                        all_outputs.extend(bs.targets)
                        all_inputs.extend(bs.reads)
                    branch_outcomes.append(
                        RuleBranchOutcome(
                            branch_label=f"Arm {idx} ({br.kind})",
                            condition=br_cond,
                            assignments=effects,
                            statement_ids=[bs.id for bs in br.statements],
                            source_span=br.source_span or stmt.source_span,
                        )
                    )

                cat = _infer_category(stmt, all_inputs, all_outputs, subject_str)
                _register_rule(
                    stmt=stmt,
                    para=para,
                    rule_name=f"Evaluate Dispatch ({subject_str[:40]})",
                    category=cat,
                    description=f"Multi-way EVALUATE dispatch on `{subject_str}` across {len(branch_outcomes)} arm(s).",
                    formal_expr=RuleExpression(
                        raw_expression=subject_str,
                        operation_type="EVALUATE_DISPATCH",
                        normalized_expression=subject_str,
                        identifiers=list(stmt.reads),
                    ),
                    inputs=all_inputs,
                    outputs=all_outputs,
                    conditions=list(cond_stack),
                    branches=branch_outcomes,
                )

                for br in stmt.branches:
                    arm_expr = br.condition.raw_text if br.condition else br.kind
                    nested_cond = RuleCondition(
                        expression=f"{subject_str} :: {arm_expr}",
                        polarity="DEFAULT_OTHER" if br.kind == "WHEN_OTHER" else "CASE_ARM",
                        nesting_depth=len(cond_stack),
                        identifiers=list(stmt.reads),
                        source_span=br.source_span or stmt.source_span,
                    )
                    for child in br.statements:
                        _visit_statement(child, para, [*cond_stack, nested_cond])
                return

            # 4. PERFORM loops & procedure calls
            if st_type == "PERFORM":
                if stmt.loop_spec is not None:
                    loop_spec_str = str(stmt.loop_spec.get("spec", "LOOP"))
                    loop_cond = RuleCondition(
                        expression=loop_spec_str,
                        polarity="LOOP_GUARD",
                        nesting_depth=len(cond_stack),
                        identifiers=list(stmt.reads),
                        source_span=stmt.source_span,
                    )
                    child_outputs: list[str] = []
                    for ch in stmt.children:
                        child_outputs.extend(ch.targets)
                    _register_rule(
                        stmt=stmt,
                        para=para,
                        rule_name=f"Loop Processing ({loop_spec_str[:40]})",
                        category=RuleCategory.CONTROL_FLOW,
                        description=f"Iterates `{loop_spec_str}`" + (f" invoking {', '.join(stmt.perform_targets)}." if stmt.perform_targets else " over inline statements."),
                        formal_expr=RuleExpression(
                            raw_expression=loop_spec_str,
                            operation_type="ITERATION_LOOP",
                            normalized_expression=loop_spec_str,
                            identifiers=list(stmt.reads),
                        ),
                        inputs=list(stmt.reads),
                        outputs=child_outputs,
                        conditions=[*cond_stack, loop_cond],
                    )
                    for ch in stmt.children:
                        _visit_statement(ch, para, [*cond_stack, loop_cond])
                return

            # 5. Data Transformation (MOVE / INITIALIZE / STRING / UNSTRING / SET)
            if st_type in ("MOVE", "INITIALIZE", "STRING", "UNSTRING", "SET"):
                raw_expr = stmt.expressions[0].raw_text if stmt.expressions else (stmt.source_span.source_text or stmt.verb)
                if not stmt.targets and not cond_stack:
                    return
                cat = _infer_category(stmt, stmt.reads, stmt.targets, raw_expr)
                target_lbl = ", ".join(stmt.targets) if stmt.targets else "STATE"
                cond_prefix = f"When {' AND '.join(c.expression for c in cond_stack)}: " if cond_stack else ""
                _register_rule(
                    stmt=stmt,
                    para=para,
                    rule_name=f"{stmt.verb} -> {target_lbl}",
                    category=cat,
                    description=f"{cond_prefix}{stmt.verb} sets {target_lbl} from `{raw_expr}`.",
                    formal_expr=RuleExpression(
                        raw_expression=raw_expr,
                        operation_type=f"{stmt.verb}_ASSIGNMENT",
                        normalized_expression=f"{target_lbl} := {raw_expr}",
                        identifiers=list(dict.fromkeys([*stmt.reads, *stmt.targets])),
                        literals=stmt.expressions[0].literals if stmt.expressions else [],
                    ),
                    inputs=stmt.reads,
                    outputs=stmt.targets,
                    conditions=list(cond_stack),
                )
                return

            # 6. File I/O workflows
            if st_type in ("OPEN", "READ", "WRITE", "REWRITE", "CLOSE"):
                target_file = stmt.file_target or "RECORD"
                raw_expr = stmt.expressions[0].raw_text if stmt.expressions else (stmt.source_span.source_text or stmt.verb)
                _register_rule(
                    stmt=stmt,
                    para=para,
                    rule_name=f"File {stmt.verb}: {target_file}",
                    category=RuleCategory.FILE_PROCESSING,
                    description=f"Performs {stmt.verb} file operation on `{target_file}`.",
                    formal_expr=RuleExpression(
                        raw_expression=raw_expr,
                        operation_type=f"FILE_{stmt.verb}",
                        normalized_expression=f"{stmt.verb}({target_file})",
                        identifiers=list(stmt.reads),
                    ),
                    inputs=stmt.reads,
                    outputs=stmt.targets,
                    conditions=list(cond_stack),
                )
                return

            # 7. Inter-program CALLs
            if st_type == "CALL":
                callee = stmt.call_target or "EXTERNAL"
                _register_rule(
                    stmt=stmt,
                    para=para,
                    rule_name=f"Program Call -> {callee}",
                    category=RuleCategory.INTER_PROGRAM_INTERACTION,
                    description=f"Invokes external/subprogram `{callee}` passing [{', '.join(stmt.reads) or 'no arguments'}].",
                    formal_expr=RuleExpression(
                        raw_expression=stmt.source_span.source_text or f"CALL {callee}",
                        operation_type="SUBPROGRAM_CALL",
                        normalized_expression=f"CALL({callee})",
                        identifiers=list(stmt.reads),
                    ),
                    inputs=stmt.reads,
                    outputs=[],
                    conditions=list(cond_stack),
                )
                return

            # 8. Unsupported / Ambiguous constructs explicitly preserved without guessing
            if stmt.support_status in (SupportClassification.UNSUPPORTED, SupportClassification.PARTIAL):
                raw_expr = stmt.source_span.source_text or stmt.verb
                _register_rule(
                    stmt=stmt,
                    para=para,
                    rule_name=f"Review Required: {stmt.verb}",
                    category=RuleCategory.CONTROL_FLOW if st_type in ("GO_TO", "ALTER") else RuleCategory.TRANSACTION,
                    description=stmt.support_note or f"Construct `{stmt.verb}` requires manual review.",
                    formal_expr=RuleExpression(
                        raw_expression=raw_expr,
                        operation_type=f"FLAGGED_{st_type}",
                        normalized_expression=raw_expr,
                        identifiers=list(stmt.reads),
                    ),
                    inputs=stmt.reads,
                    outputs=stmt.targets,
                    conditions=list(cond_stack),
                )

        for para in program_ir.paragraphs:
            for stmt in para.statements:
                _visit_statement(stmt, para, [])

        return DeterministicExtractionResult(rules=rules, diagnostics=diagnostics)
