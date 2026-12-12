"""Deterministic + Schema-Validated AI Test Case Generator for COBOL vs Java Equivalence."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.agents.llm_provider import LLMProvider, LLMProviderError, NoOpLLMProvider
from app.business_rules.schemas import BusinessRuleSchema
from app.migration.ir import MigrationIR, MigrationUnitIR, MigrationVariableIR

TestCategory = Literal[
    "NORMAL",
    "BOUNDARY",
    "ZERO",
    "MINIMUM",
    "MAXIMUM",
    "NEGATIVE",
    "DECIMAL_PRECISION",
    "INVALID_INPUT",
    "CONDITIONAL_BRANCH",
    "LOOP_BOUNDARY",
    "OVERFLOW",
    "ERROR_HANDLING",
]

GenerationMethod = Literal[
    "DETERMINISTIC_IR",
    "DETERMINISTIC_RULE",
    "FIXTURE",
    "AI_SUGGESTED_VALIDATED",
]

_COND_COMPARE_RE = re.compile(
    r"([A-Z][A-Z0-9-]*)\s*(>=|<=|<>|=|>|<|GREATER\s+THAN\s+OR\s+EQUAL\s+TO|LESS\s+THAN\s+OR\s+EQUAL\s+TO|GREATER\s+THAN|LESS\s+THAN|EQUAL\s+TO)\s*([+-]?\d+(?:\.\d+)?|['\"][^'\"]*['\"])",
    re.IGNORECASE,
)


class GeneratedTestCase(BaseModel):
    """Canonical test vector sent to both COBOL and Java runners."""

    test_id: str
    program_id: str
    title: str
    category: TestCategory
    generation_method: GenerationMethod
    input_values: dict[str, str] = Field(default_factory=dict)
    stdin_lines: list[str] = Field(default_factory=list)
    file_inputs: dict[str, str] = Field(default_factory=dict)
    input_encoding: str = "UTF-8"
    is_intentionally_invalid: bool = False
    expected_behavior: str | None = None
    expected_error_or_overflow: bool = False
    related_rule_ids: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)
    generation_rationale: str | None = None
    execution_status: str = "PENDING"


class GeneratedTestSuite(BaseModel):
    """Complete generated differential suite across all programs in a MigrationIR."""

    suite_name: str
    migration_id: str
    project_id: str
    cases: list[GeneratedTestCase] = Field(default_factory=list)
    covered_categories: list[str] = Field(default_factory=list)
    covered_rule_ids: list[str] = Field(default_factory=list)
    uncovered_rule_ids: list[str] = Field(default_factory=list)
    ai_suggestions_count: int = 0
    ai_suggestions_rejected: int = 0


class _AISuggestedVector(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    category: TestCategory
    input_values: dict[str, str] = Field(default_factory=dict)
    is_intentionally_invalid: bool = False
    expected_behavior: str = Field(default="Verify equivalence between COBOL and Java.")
    related_rule_ids: list[str] = Field(default_factory=list)


class _AISuggestedSuite(BaseModel):
    cases: list[_AISuggestedVector] = Field(default_factory=list, max_length=6)


def _max_value_str(digits: int, scale: int) -> str:
    int_digits = max(1, digits - scale)
    whole = "9" * min(int_digits, 12)
    if scale > 0:
        return f"{whole}.{'9' * min(scale, 6)}"
    return whole


def _min_quantum_str(scale: int) -> str:
    if scale <= 0:
        return "1"
    return f"0.{'0' * (scale - 1)}1"


def _default_input_snapshot(unit: MigrationUnitIR) -> dict[str, str]:
    defaults: dict[str, str] = {}
    for v in unit.variables:
        if v.name == "FILLER" or v.is_group or v.level in (66, 88):
            continue
        if v.initial_value_literal is not None:
            defaults[v.name] = str(v.initial_value_literal)
        elif v.canonical_type in ("NUMERIC_DECIMAL", "NUMERIC_INTEGER"):
            scale = v.scale or 0
            defaults[v.name] = f"0.{'0' * scale}" if scale > 0 else "0"
        else:
            defaults[v.name] = ""
    return defaults


def _find_input_candidates(unit: MigrationUnitIR) -> list[MigrationVariableIR]:
    """Identify numeric and alphanumeric fields likely representing program inputs."""
    candidates: list[MigrationVariableIR] = []
    for v in unit.variables:
        if v.name == "FILLER" or v.is_group or v.level in (66, 88) or v.occurs_max:
            continue
        if v.canonical_type in ("NUMERIC_INTEGER", "NUMERIC_DECIMAL", "ALPHANUMERIC", "ALPHABETIC"):
            candidates.append(v)
    return candidates


def _format_decimal_step(val: Decimal, delta: Decimal, scale: int) -> str:
    quant = Decimal("1") if scale <= 0 else Decimal(f"1e-{scale}")
    res = (val + delta).quantize(quant)
    return str(res)


def _walk_statements(stmts: list[Any]) -> list[Any]:
    """Flatten nested branch and child statements while preserving lexical execution order."""
    ordered: list[Any] = []
    for st in stmts:
        ordered.append(st)
        for br in getattr(st, "branches", []) or []:
            ordered.extend(_walk_statements(getattr(br, "statements", []) or []))
        children = getattr(st, "children", []) or []
        if children:
            ordered.extend(_walk_statements(children))
    return ordered


def _collect_unit_dataflow(
    unit: MigrationUnitIR,
    candidate_names: set[str],
) -> tuple[set[str], set[str], dict[str, set[str]], list[set[str]]]:
    """Infer likely external inputs, written targets, transitive dependencies, and interacting variable clusters."""
    read_before_write: set[str] = set()
    written_vars: set[str] = set()
    var_deps: dict[str, set[str]] = {}
    interacting_sets: list[set[str]] = []

    def _stmt_reads(st: Any) -> set[str]:
        found: set[str] = set(r.upper() for r in (getattr(st, "reads", []) or []))
        cond = getattr(st, "condition", None)
        if cond is not None:
            found.update(i.upper() for i in (getattr(cond, "identifiers", []) or []))
        for expr in getattr(st, "expressions", []) or []:
            found.update(i.upper() for i in (getattr(expr, "identifiers", []) or []))
        return found

    for para in unit.paragraphs:
        for st in _walk_statements(para.statements):
            reads = {r for r in _stmt_reads(st) if r in candidate_names}
            targets = {t.upper() for t in (getattr(st, "targets", []) or []) if t.upper() in candidate_names}
            for r in reads:
                if r not in written_vars:
                    read_before_write.add(r)

            # Propagate transitive external input dependencies for targets
            transitive_reads: set[str] = set()
            for r in reads:
                if r in var_deps:
                    transitive_reads.update(var_deps[r])
                if r in read_before_write or r not in written_vars:
                    transitive_reads.add(r)

            if len(transitive_reads) >= 2:
                interacting_sets.append(transitive_reads)

            for tgt in targets:
                written_vars.add(tgt)
                if transitive_reads:
                    var_deps[tgt] = set(transitive_reads)

    return read_before_write, written_vars, var_deps, interacting_sets


def _nominal_numeric_value(var: MigrationVariableIR, variant: int = 0) -> str:
    """Synthesize a bounded, non-zero representative numeric value respecting PIC digits & scale."""
    digits = max(1, var.digits or 5)
    scale = max(0, var.scale or 0)
    int_digits = max(1, digits - scale)
    cap = (10 ** min(int_digits, 6)) - 1

    if scale > 0:
        # Non-zero fractional mantissas expose rounding/truncation behavior in multi-term arithmetic
        templates = [("12", "35"), ("15", "17"), ("25", "55"), ("37", "37")]
        whole_s, frac_s = templates[variant % len(templates)]
        whole_n = min(cap, max(1, int(whole_s)))
        if scale > len(frac_s):
            frac_padded = frac_s + ("5" * (scale - len(frac_s)))
        else:
            frac_padded = frac_s[:scale]
        raw = Decimal(f"{whole_n}.{frac_padded}")
        return _format_decimal_step(raw, Decimal("0"), scale)

    int_templates = [12, 17, 25, 37]
    val = min(cap, max(1, int_templates[variant % len(int_templates)]))
    return str(val)


def _select_input_numeric_vars(
    num_vars: list[MigrationVariableIR],
    external_reads: set[str],
    written_vars: set[str],
    unit_rules: list[BusinessRuleSchema],
) -> list[MigrationVariableIR]:
    """Identify numeric fields that act as program inputs rather than purely derived intermediates/outputs."""
    rule_inputs: set[str] = set()
    for rb in unit_rules:
        for iv in rb.input_variables:
            rule_inputs.add(iv.name.upper())
        for cond in rb.conditions:
            for m in _COND_COMPARE_RE.findall(cond.expression or ""):
                rule_inputs.add(m[0].upper())

    prioritized = [
        v for v in num_vars
        if v.name.upper() in external_reads
        or (v.name.upper() in rule_inputs and v.name.upper() not in written_vars and v.initial_value_kind == "NONE")
    ]
    return prioritized if prioritized else num_vars[:4]


def _extract_interacting_groups(
    *,
    unit: MigrationUnitIR,
    unit_rules: list[BusinessRuleSchema],
    input_num_names: set[str],
    dataflow_groups: list[set[str]],
    var_deps: dict[str, set[str]],
) -> list[tuple[list[str], list[str], tuple[str, Decimal] | None]]:
    """Return bounded list of (ordered_input_vars, rule_ids, (thresh_var, threshold) | None) interacting groups."""
    groups: list[tuple[list[str], list[str], tuple[str, Decimal] | None]] = []
    seen_pairs: set[tuple[str, ...]] = set()

    for rb in unit_rules:
        group_vars: set[str] = set()
        raw_ids = {i.upper() for i in rb.formal_expression.identifiers}
        raw_ids.update(iv.name.upper() for iv in rb.input_variables)
        cond_expr = " ; ".join(c.expression for c in rb.conditions) or rb.formal_expression.raw_expression
        for ident in raw_ids:
            if ident in input_num_names:
                group_vars.add(ident)
            elif ident in var_deps:
                group_vars.update(d for d in var_deps[ident] if d in input_num_names)
        thresh_info: tuple[str, Decimal] | None = None
        cm = _COND_COMPARE_RE.search(cond_expr)
        if cm:
            cvar = cm.group(1).upper()
            if cvar in input_num_names:
                group_vars.add(cvar)
                try:
                    thresh_info = (cvar, Decimal(cm.group(3).strip("'\"")))
                except Exception:
                    thresh_info = None
        if len(group_vars) >= 2:
            if thresh_info is not None:
                ordered = [thresh_info[0]] + sorted(v for v in group_vars if v != thresh_info[0])
            else:
                ordered = sorted(group_vars)
            key = tuple(sorted(ordered[:4]))
            if key not in seen_pairs:
                seen_pairs.add(key)
                groups.append((ordered[:4], [rb.rule_code], thresh_info))

    for dgrp in dataflow_groups:
        filtered = sorted(v for v in dgrp if v in input_num_names)
        if len(filtered) >= 2:
            key = tuple(filtered[:4])
            if key not in seen_pairs:
                seen_pairs.add(key)
                groups.append((filtered[:4], [], None))

    # Fallback: pair first two input numeric fields so multi-input programs always exercise interaction
    if not groups and len(input_num_names) >= 2:
        ordered = sorted(input_num_names)[:3]
        groups.append((ordered, [rb.rule_code for rb in unit_rules[:3]], None))

    return groups[:3]


class TestCaseGenerator:
    """Synthesizes multi-category deterministic + AI-validated differential test vectors."""

    def generate_suite(
        self,
        *,
        migration_id: str,
        project_id: str,
        migration_ir: MigrationIR,
        rules: list[BusinessRuleSchema] | None = None,
        llm_provider: LLMProvider | None = None,
        enable_ai: bool = True,
    ) -> GeneratedTestSuite:
        seq = 0
        cases: list[GeneratedTestCase] = []
        seen_signatures: set[tuple[str, tuple[tuple[str, str], ...], tuple[str, ...]]] = set()
        ai_accepted = 0
        ai_rejected = 0

        def _add_case(
            *,
            program_id: str,
            title: str,
            category: TestCategory,
            method: GenerationMethod,
            inputs: dict[str, str],
            stdin_lines: list[str] | None = None,
            file_inputs: dict[str, str] | None = None,
            is_invalid: bool = False,
            expected_err: bool = False,
            expected_behavior: str | None = None,
            rule_ids: list[str] | None = None,
            refs: list[str] | None = None,
            rationale: str | None = None,
        ) -> None:
            nonlocal seq
            sig = (program_id, tuple(sorted(inputs.items())), tuple(stdin_lines or []))
            if sig in seen_signatures:
                return
            seen_signatures.add(sig)
            seq += 1
            cases.append(
                GeneratedTestCase(
                    test_id=f"TC-{seq:04d}",
                    program_id=program_id,
                    title=title,
                    category=category,
                    generation_method=method,
                    input_values=inputs,
                    stdin_lines=stdin_lines or [],
                    file_inputs=file_inputs or {},
                    is_intentionally_invalid=is_invalid,
                    expected_error_or_overflow=expected_err,
                    expected_behavior=expected_behavior,
                    related_rule_ids=rule_ids or [],
                    source_references=refs or [],
                    generation_rationale=rationale,
                )
            )

        rules_by_prog: dict[str, list[BusinessRuleSchema]] = {}
        for r in rules or []:
            rules_by_prog.setdefault(r.program_id, []).append(r)

        for unit in migration_ir.units:
            base = _default_input_snapshot(unit)
            prog_ref = f"{unit.source_filename}:1"
            all_prog_rule_ids = [rb.rule_code for rb in unit.business_rules]

            # 1. NORMAL baseline vector using initialized WORKING-STORAGE / default inputs
            _add_case(
                program_id=unit.program_id,
                title=f"{unit.program_id}: Normal initialized baseline execution",
                category="NORMAL",
                method="DETERMINISTIC_IR",
                inputs=dict(base),
                expected_behavior="Baseline execution with initial WORKING-STORAGE defaults produces matching DISPLAY & state.",
                rule_ids=all_prog_rule_ids[:5],
                refs=[prog_ref],
            )

            candidates = _find_input_candidates(unit)
            num_vars = [v for v in candidates if v.canonical_type in ("NUMERIC_INTEGER", "NUMERIC_DECIMAL")]
            str_vars = [v for v in candidates if v.canonical_type in ("ALPHANUMERIC", "ALPHABETIC")]
            unit_rules = rules_by_prog.get(unit.program_id, [])
            num_var_by_name = {v.name.upper(): v for v in num_vars}

            # Infer external program inputs & interacting variable sets generically from IR + Rules
            external_reads, written_vars, var_deps, dataflow_groups = _collect_unit_dataflow(unit, set(num_var_by_name.keys()))
            input_num_vars = _select_input_numeric_vars(num_vars, external_reads, written_vars, unit_rules)
            input_num_names = {v.name.upper() for v in input_num_vars}

            nominal_base = dict(base)
            for idx, inv in enumerate(input_num_vars):
                cur_str = base.get(inv.name, "0")
                try:
                    is_zero = Decimal(cur_str) == 0
                except Exception:
                    is_zero = cur_str in ("", "0", "0.0", "0.00")
                if is_zero:
                    nominal_base[inv.name] = _nominal_numeric_value(inv, idx)

            if len(input_num_vars) >= 2 and nominal_base != base:
                _add_case(
                    program_id=unit.program_id,
                    title=f"{unit.program_id}: Composite nominal non-zero input baseline",
                    category="NORMAL",
                    method="DETERMINISTIC_IR",
                    inputs=dict(nominal_base),
                    expected_behavior="Exercises dependent formulas with non-zero PIC-valid nominal inputs across all operands.",
                    rule_ids=all_prog_rule_ids[:5],
                    refs=[prog_ref],
                    rationale="Populated all inferred external numeric inputs with distinct fractional/integer nominal values to prevent zero-multiplication collapse.",
                )

            # 2. ZERO vector across numeric inputs (guard non-divisor zero if clear)
            if num_vars:
                zero_inputs = dict(base)
                for nv in num_vars:
                    zero_inputs[nv.name] = "0." + ("0" * (nv.scale or 0)) if (nv.scale or 0) > 0 else "0"
                _add_case(
                    program_id=unit.program_id,
                    title=f"{unit.program_id}: Zero numeric inputs check",
                    category="ZERO",
                    method="DETERMINISTIC_IR",
                    inputs=zero_inputs,
                    expected_behavior="All numeric operands initialized to 0; check zero arithmetic/division guards.",
                    refs=[f"{v.source_span.file}:{v.source_span.start_line}" for v in num_vars[:3]],
                )

            # 3. BOUNDARY / MINIMUM / MAXIMUM / NEGATIVE / DECIMAL_PRECISION / OVERFLOW vectors
            for nv in input_num_vars[:4]:
                digits = nv.digits or 5
                scale = nv.scale or 0
                ref = f"{nv.source_span.file}:{nv.source_span.start_line}"

                # MINIMUM
                min_inputs = dict(base)
                if nv.signed:
                    min_inputs[nv.name] = "-" + _max_value_str(digits, scale)
                else:
                    min_inputs[nv.name] = _min_quantum_str(scale)
                _add_case(
                    program_id=unit.program_id,
                    title=f"{unit.program_id}: Minimum domain value for {nv.name}",
                    category="MINIMUM",
                    method="DETERMINISTIC_IR",
                    inputs=min_inputs,
                    expected_behavior=f"Minimum valid domain value for PIC {nv.pic_raw}.",
                    refs=[ref],
                )

                # MAXIMUM
                max_inputs = dict(base)
                max_inputs[nv.name] = _max_value_str(digits, scale)
                _add_case(
                    program_id=unit.program_id,
                    title=f"{unit.program_id}: Maximum representable value for {nv.name}",
                    category="MAXIMUM",
                    method="DETERMINISTIC_IR",
                    inputs=max_inputs,
                    expected_behavior=f"Max representable magnitude for PIC {nv.pic_raw}.",
                    refs=[ref],
                )

                # NEGATIVE
                if nv.signed:
                    neg_inputs = dict(base)
                    neg_inputs[nv.name] = "-" + ("12.55" if scale >= 2 else "5")
                    _add_case(
                        program_id=unit.program_id,
                        title=f"{unit.program_id}: Negative signed value for {nv.name}",
                        category="NEGATIVE",
                        method="DETERMINISTIC_IR",
                        inputs=neg_inputs,
                        expected_behavior=f"Signed arithmetic/sign placement equivalence on {nv.name}.",
                        refs=[ref],
                    )
                else:
                    inv_neg = dict(base)
                    inv_neg[nv.name] = "-10"
                    _add_case(
                        program_id=unit.program_id,
                        title=f"{unit.program_id}: Invalid negative probe on unsigned {nv.name}",
                        category="INVALID_INPUT",
                        method="DETERMINISTIC_IR",
                        inputs=inv_neg,
                        is_invalid=True,
                        expected_behavior=f"Unsigned PIC {nv.pic_raw} strips negative sign matching COBOL unsigned semantics.",
                        refs=[ref],
                    )

                # DECIMAL_PRECISION midpoint rounding / truncation check (seeded with nominal partners)
                if scale > 0 or nv.canonical_type == "NUMERIC_DECIMAL":
                    dec_inputs = dict(nominal_base)
                    frac = "5" * max(2, scale)
                    dec_inputs[nv.name] = f"41.{frac[:scale]}" if scale > 0 else "41.55"
                    _add_case(
                        program_id=unit.program_id,
                        title=f"{unit.program_id}: Decimal midpoint precision check on {nv.name}",
                        category="DECIMAL_PRECISION",
                        method="DETERMINISTIC_IR",
                        inputs=dec_inputs,
                        expected_behavior="Verify ROUNDED (HALF_UP) vs COBOL default DOWN truncation.",
                        refs=[ref],
                        rationale=f"Midpoint fractional value on {nv.name} combined with non-zero partner nominals.",
                    )

                # OVERFLOW check
                ov_inputs = dict(base)
                ov_inputs[nv.name] = "9" * min(digits + 2, 14) + (".99" if scale > 0 else "")
                _add_case(
                    program_id=unit.program_id,
                    title=f"{unit.program_id}: Overflow/high-order truncation probe on {nv.name}",
                    category="OVERFLOW",
                    method="DETERMINISTIC_IR",
                    inputs=ov_inputs,
                    expected_err=any(
                        getattr(s, "on_size_error", None)
                        for p in unit.paragraphs
                        for s in p.statements
                    ),
                    expected_behavior="Verify COBOL high-order truncation or ON SIZE ERROR handler equivalence.",
                    refs=[ref],
                )

            # String & Invalid alphanumeric vectors
            for sv in str_vars[:2]:
                ln = sv.length or 8
                ref = f"{sv.source_span.file}:{sv.source_span.start_line}"
                padded_inputs = dict(base)
                padded_inputs[sv.name] = "X" * min(ln + 4, 64)
                _add_case(
                    program_id=unit.program_id,
                    title=f"{unit.program_id}: Oversized string truncation check for {sv.name}",
                    category="BOUNDARY",
                    method="DETERMINISTIC_IR",
                    inputs=padded_inputs,
                    expected_behavior=f"Fixed-width PIC X({ln}) truncation and trailing space preservation.",
                    refs=[ref],
                )

            # 4. Business-Rule & Conditional Branch Boundary-On / Boundary-Off Vectors
            for rb in unit_rules:
                cond_expr = " ; ".join(c.expression for c in rb.conditions) or rb.formal_expression.raw_expression
                match = _COND_COMPARE_RE.search(cond_expr)
                if match:
                    vname = match.group(1).upper()
                    thresh_raw = match.group(3).strip("'\"")
                    if vname in base:
                        var_meta = next((v for v in unit.variables if v.name == vname), None)
                        scale = var_meta.scale if var_meta else 2
                        try:
                            t_dec = Decimal(thresh_raw)
                            quantum = Decimal("1") if scale == 0 else Decimal(f"1e-{scale}")
                            for label, delta in [("below", -quantum), ("exact", Decimal("0")), ("above", quantum)]:
                                b_in = dict(nominal_base)
                                val_dec = t_dec + delta
                                if var_meta and not var_meta.signed and val_dec < 0:
                                    val_dec = Decimal("0")
                                b_in[vname] = _format_decimal_step(val_dec, Decimal("0"), scale)
                                _add_case(
                                    program_id=unit.program_id,
                                    title=f"{unit.program_id}: {rb.rule_code} threshold {label} ({vname}={b_in[vname]})",
                                    category="BOUNDARY" if label == "exact" else "CONDITIONAL_BRANCH",
                                    method="DETERMINISTIC_RULE",
                                    inputs=b_in,
                                    expected_behavior=f"Exercises rule {rb.rule_code} boundary ({cond_expr}).",
                                    rule_ids=[rb.rule_code],
                                    refs=[f"{unit.source_filename}"],
                                    rationale=f"Threshold {label} for {vname} paired with non-zero nominal partner inputs.",
                                )
                        except Exception:
                            pass
                # 88-level conditions
                for v in unit.variables:
                    for c88 in v.conditions_88:
                        if str(c88["name"]).upper() in cond_expr.upper():
                            for val in c88.get("values", [])[:2]:
                                c_in = dict(nominal_base)
                                c_in[v.name] = str(val).strip("'\"")
                                _add_case(
                                    program_id=unit.program_id,
                                    title=f"{unit.program_id}: Level-88 {c88['name']} match for {rb.rule_code}",
                                    category="CONDITIONAL_BRANCH",
                                    method="DETERMINISTIC_RULE",
                                    inputs=c_in,
                                    expected_behavior=f"Triggers 88-level condition {c88['name']}.",
                                    rule_ids=[rb.rule_code],
                                    refs=[f"{v.source_span.file}:{v.source_span.start_line}"],
                                )

            # 4b. Bounded Pairwise Interacting-Variable Vectors (fractional + threshold offsets)
            interacting_groups = _extract_interacting_groups(
                unit=unit,
                unit_rules=unit_rules,
                input_num_names=input_num_names,
                dataflow_groups=dataflow_groups,
                var_deps=var_deps,
            )
            pairwise_added = 0
            max_pairwise = 6
            for grp_vars, grp_rule_ids, thresh_info in interacting_groups:
                if pairwise_added >= max_pairwise:
                    break
                # Generate fractional cross-combinations across interacting operands
                for v_idx in (0, 1):
                    if pairwise_added >= max_pairwise:
                        break
                    p_in = dict(nominal_base)
                    for pos, gvar in enumerate(grp_vars):
                        vm = num_var_by_name.get(gvar)
                        if vm is not None:
                            p_in[gvar] = _nominal_numeric_value(vm, pos + v_idx + 1)
                    _add_case(
                        program_id=unit.program_id,
                        title=f"{unit.program_id}: Interacting fractional pair ({', '.join(grp_vars[:2])}) #{v_idx + 1}",
                        category="DECIMAL_PRECISION",
                        method="DETERMINISTIC_IR",
                        inputs=p_in,
                        expected_behavior=f"Verifies joint arithmetic precision and rounding across interacting variables {', '.join(grp_vars)}.",
                        rule_ids=grp_rule_ids or all_prog_rule_ids[:3],
                        refs=[prog_ref],
                        rationale=f"Jointly varies interacting variables {grp_vars} using distinct non-zero fractional values to uncover multiplicative/division rounding diffs.",
                    )
                    pairwise_added += 1

                # When group has a comparison threshold, also combine explicit above/below offset with non-zero fractional partner
                if thresh_info is not None and len(grp_vars) >= 2 and pairwise_added < max_pairwise:
                    thresh_name, grp_thresh = thresh_info
                    lead_var = num_var_by_name.get(thresh_name)
                    partner_name = next((v for v in grp_vars if v != thresh_name), None)
                    partner_var = num_var_by_name.get(partner_name) if partner_name else None
                    if lead_var and partner_var:
                        l_scale = max(0, lead_var.scale or 0)
                        l_digits = max(1, lead_var.digits or 5)
                        l_cap = Decimal((10 ** max(1, l_digits - l_scale)) - 1)
                        offset = Decimal("2.55") if l_scale >= 2 else Decimal("2")
                        for lbl, val_cand in [
                            ("below-frac", max(Decimal("0") if not lead_var.signed else -l_cap, grp_thresh - offset)),
                            ("above-frac", min(l_cap, grp_thresh + offset)),
                        ]:
                            if pairwise_added >= max_pairwise:
                                break
                            p_in = dict(nominal_base)
                            p_in[lead_var.name] = _format_decimal_step(val_cand, Decimal("0"), l_scale)
                            p_in[partner_var.name] = _nominal_numeric_value(partner_var, 1 if lbl == "above-frac" else 2)
                            _add_case(
                                program_id=unit.program_id,
                                title=f"{unit.program_id}: Pairwise branch {lbl} ({lead_var.name}={p_in[lead_var.name]}, {partner_var.name}={p_in[partner_var.name]})",
                                category="CONDITIONAL_BRANCH",
                                method="DETERMINISTIC_RULE",
                                inputs=p_in,
                                expected_behavior=f"Exercises rule threshold branch {lbl} together with non-zero partner {partner_var.name}.",
                                rule_ids=grp_rule_ids,
                                refs=[prog_ref],
                                rationale=f"Combines fractional {lbl} offset around rule threshold {grp_thresh} with distinct fractional partner {partner_var.name}.",
                            )
                            pairwise_added += 1

            # 5. LOOP_BOUNDARY & ERROR_HANDLING vectors
            for para in unit.paragraphs:
                for st in para.statements:
                    if st.statement_type == "PERFORM" and st.loop_spec:
                        loop_targets: list[tuple[str, str]] = []
                        lvar = str(st.loop_spec.get("var", "")).upper()
                        cvar = str(st.loop_spec.get("count", "")).upper()
                        until_txt = str(st.loop_spec.get("until", ""))
                        if lvar and lvar in base:
                            loop_targets.extend([(lvar, "0"), (lvar, "2")])
                        if cvar and cvar in base:
                            loop_targets.extend([(cvar, "0"), (cvar, "1"), (cvar, "2")])
                        um = _COND_COMPARE_RE.search(until_txt)
                        if um:
                            uvar = um.group(1).upper()
                            uval_raw = um.group(3).strip("'\"")
                            if uvar in base and uval_raw.isdigit():
                                n = int(uval_raw)
                                loop_targets.extend([(uvar, str(max(0, n))), (uvar, str(n + 1))])
                        for tgt_var, lval in loop_targets:
                            l_in = dict(base)
                            l_in[tgt_var] = lval
                            _add_case(
                                program_id=unit.program_id,
                                title=f"{unit.program_id}: Loop counter boundary ({tgt_var}={lval})",
                                category="LOOP_BOUNDARY",
                                method="DETERMINISTIC_IR",
                                inputs=l_in,
                                expected_behavior=f"Loop termination/entry edge case at {st.source_span.file}:{st.source_span.start_line}.",
                                refs=[f"{st.source_span.file}:{st.source_span.start_line}"],
                            )
                    if st.on_size_error:
                        _add_case(
                            program_id=unit.program_id,
                            title=f"{unit.program_id}: ON SIZE ERROR handler path ({st.verb})",
                            category="ERROR_HANDLING",
                            method="DETERMINISTIC_IR",
                            inputs={k: ("99999999" if v and k in {nv.name for nv in num_vars} else v) for k, v in base.items()},
                            expected_err=True,
                            expected_behavior="Verifies ON SIZE ERROR fallback branch triggers identically.",
                            refs=[f"{st.source_span.file}:{st.source_span.start_line}"],
                        )
                    if st.statement_type in ("OPEN", "READ", "WRITE"):
                        _add_case(
                            program_id=unit.program_id,
                            title=f"{unit.program_id}: Empty input file / AT END path",
                            category="ERROR_HANDLING",
                            method="DETERMINISTIC_IR",
                            inputs=dict(base),
                            file_inputs={"INPUT.DAT": ""},
                            expected_behavior="Verifies empty batch file triggers AT END immediately without record loss.",
                            refs=[f"{st.source_span.file}:{st.source_span.start_line}"],
                        )

            # 6. Optional AI-suggested validated edge cases
            if enable_ai and llm_provider and not isinstance(llm_provider, NoOpLLMProvider) and llm_provider.is_available():
                known_vars = {v.name: v for v in unit.variables if not v.is_group and v.level not in (66, 88)}
                try:
                    ai_res = llm_provider.complete_structured(
                        system_prompt=(
                            "You suggest additional edge-case test vectors for COBOL-to-Java verification. "
                            "Use ONLY variable names provided in the input schema. Do not invent variables."
                        ),
                        user_prompt=(
                            f"Program: {unit.program_id}\n"
                            f"Variables: {[{'name': v.name, 'pic': v.pic_raw, 'cat': v.canonical_type} for v in known_vars.values()]}\n"
                            f"Rules: {[{'code': r.rule_code, 'cond': [c.expression for c in r.conditions]} for r in unit_rules[:10]]}"
                        ),
                        response_model=_AISuggestedSuite,
                    )
                    for item in ai_res.parsed.cases:
                        # Strict schema validation: every referenced key must exist in known_vars
                        normalized_kv: dict[str, str] = {}
                        valid_keys = True
                        for k, val in item.input_values.items():
                            up_k = k.strip().upper()
                            if up_k not in known_vars:
                                valid_keys = False
                                break
                            normalized_kv[up_k] = str(val)
                        if not valid_keys or not normalized_kv:
                            ai_rejected += 1
                            continue
                        merged = dict(base)
                        merged.update(normalized_kv)
                        _add_case(
                            program_id=unit.program_id,
                            title=item.title,
                            category=item.category,
                            method="AI_SUGGESTED_VALIDATED",
                            inputs=merged,
                            is_invalid=item.is_intentionally_invalid,
                            expected_behavior=item.expected_behavior,
                            rule_ids=[r for r in item.related_rule_ids if r in all_prog_rule_ids],
                            refs=[prog_ref],
                        )
                        ai_accepted += 1
                except LLMProviderError:
                    pass

        covered_rules = sorted({rid for c in cases for rid in c.related_rule_ids})
        all_rules = sorted({rb.rule_code for u in migration_ir.units for rb in u.business_rules})
        uncovered_rules = [r for r in all_rules if r not in covered_rules]
        covered_cats = sorted({c.category for c in cases})

        return GeneratedTestSuite(
            suite_name=f"Equivalence Suite ({len(cases)} vectors)",
            migration_id=migration_id,
            project_id=project_id,
            cases=cases,
            covered_categories=covered_cats,
            covered_rule_ids=covered_rules,
            uncovered_rule_ids=uncovered_rules,
            ai_suggestions_count=ai_accepted,
            ai_suggestions_rejected=ai_rejected,
        )
