"""Unit tests for Layer A Deterministic Rule Extraction and Rule Dependency Graph."""

from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from app.analyzer.orchestrator import ProjectSourceInput, analyze_cobol_project
from app.business_rules.dependency_graph import build_rule_dependency_graph
from app.business_rules.deterministic_extractor import DeterministicRuleExtractor
from app.business_rules.orchestrator import run_rule_extraction
from app.business_rules.schemas import RuleCategory, RuleValidationStatus
from app.ingestion.format_detector import SourceFormat, detect_cobol_format
from app.ingestion.service import classify_cobol_source

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "legacy_samples"


def _analyze_and_extract(rel_paths: list[str], copybook_dirs: list[str] | None = None):
    project_id = uuid.uuid4()
    sources: list[ProjectSourceInput] = []
    texts: dict[str, str] = {}
    hashes: dict[str, str] = {}
    for rel in rel_paths:
        p = SAMPLES_DIR / rel
        raw = p.read_bytes()
        text = raw.decode("utf-8")
        sha = hashlib.sha256(raw).hexdigest()
        fmt = detect_cobol_format(text, "auto").source_format
        cls, is_main, _ = classify_cobol_source(rel, text)
        sources.append(ProjectSourceInput(rel, cls, is_main, fmt, sha, text))
        texts[rel] = text
        hashes[rel] = sha

    analysis = analyze_cobol_project(sources=sources, copybook_dirs=copybook_dirs)
    bundle = run_rule_extraction(
        project_id=project_id,
        analysis_bundle=analysis,
        source_texts_by_file=texts,
        source_hashes=hashes,
        enable_ai_interpretation=False,
    )
    return bundle


def test_extracts_payroll_tax_net_pay_and_paired_conditional_branches() -> None:
    bundle = _analyze_and_extract(["payroll/PAYROLLTAX.cbl"])
    rules = bundle.rules
    assert len(rules) >= 5

    tax_rule = next(r for r in rules if "WS-TAX" in [o.name for o in r.output_variables])
    assert tax_rule.rule_category == RuleCategory.FINANCIAL
    assert tax_rule.formal_expression.operation_type == "MULTIPLICATION"
    assert [i.name for i in tax_rule.input_variables] == ["WS-SALARY"]
    assert tax_rule.source_references[0].file == "payroll/PAYROLLTAX.cbl"
    assert tax_rule.source_references[0].start_line == 11
    assert tax_rule.validation_status == RuleValidationStatus.EXTRACTED

    # Conditional bonus rule must capture Branch 1 (>) and Branch 2 (<=)
    cond_rule = next(r for r in rules if r.formal_expression.operation_type == "CONDITIONAL_BRANCH")
    assert len(cond_rule.branches) == 2
    assert "WS-SALARY > 50000" in cond_rule.branches[0].condition.expression
    assert "WS-SALARY <= 50000" in cond_rule.branches[1].condition.expression

    # Rule dependency graph connects WS-SALARY -> tax_rule -> WS-TAX -> net_rule -> WS-NET-PAY
    edge_tuples = {(e.source, e.relationship_type, e.target) for e in bundle.dependency_graph.edges}
    net_rule = next(
        r for r in rules
        if "WS-NET-PAY" in [o.name for o in r.output_variables] and r.formal_expression.operation_type == "COMPUTE_ASSIGNMENT"
    )
    assert ("VAR:PAYROLLTAX:WS-SALARY", "INPUT_TO_RULE", f"RULE:{tax_rule.rule_code}") in edge_tuples
    assert (f"RULE:{tax_rule.rule_code}", "DERIVED_BY_RULE", "VAR:PAYROLLTAX:WS-TAX") in edge_tuples
    assert (f"RULE:{tax_rule.rule_code}", "RULE_DEPENDS_ON_RULE", f"RULE:{net_rule.rule_code}") in edge_tuples
    assert (f"RULE:{net_rule.rule_code}", "DERIVED_BY_RULE", "VAR:PAYROLLTAX:WS-NET-PAY") in edge_tuples


def test_extracts_banking_inventory_nested_loops_multipara_and_unsupported() -> None:
    bundle = _analyze_and_extract([
        "banking/BANKTXN.cbl",
        "inventory/INVUPD.cbl",
        "nested/NESTEDIF.cbl",
        "loops/LOOPPROC.cbl",
        "multipara/MULTIPARA.cbl",
        "unsupported/CICSTEST.cbl",
    ])
    by_prog: dict[str, list] = {}
    for r in bundle.rules:
        by_prog.setdefault(r.program_id, []).append(r)

    # Banking withdrawal validation + deposit balance update
    bank_rules = by_prog["BANKTXN"]
    assert any(r.rule_category == RuleCategory.ERROR_HANDLING for r in bank_rules)
    assert any(
        any(c.polarity == "NEGATED" for c in r.conditions)
        for r in bank_rules
    )

    # Inventory reorder threshold
    inv_rules = by_prog["INVUPD"]
    assert any(r.rule_category == RuleCategory.VALIDATION for r in inv_rules)

    # Nested IF retains multi-depth condition stack
    nested_rules = by_prog["NESTEDIF"]
    assert any(any(c.nesting_depth >= 2 for c in r.conditions) for r in nested_rules)

    # Loop accumulation
    loop_rules = by_prog["LOOPPROC"]
    assert any(r.rule_category == RuleCategory.CONTROL_FLOW for r in loop_rules)

    # Multi-paragraph procedures represented in graph
    graph = build_rule_dependency_graph(by_prog["MULTIPARA"])
    proc_nodes = [n for n in graph.nodes if n.node_type == "PROCEDURE"]
    assert len(proc_nodes) >= 2

    # Unsupported constructs flagged explicitly, never marked VALIDATED/EXTRACTED cleanly
    cics_rules = by_prog["CICSTEST"]
    assert any(r.validation_status == RuleValidationStatus.UNSUPPORTED for r in cics_rules)
    assert any(r.validation_status == RuleValidationStatus.AMBIGUOUS for r in cics_rules)
    assert bundle.rules[0].model_dump_json()  # JSON serializable


def test_duplicate_statement_fingerprint_deduplication() -> None:
    src = (
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. DUPDEMO.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01  WS-A PIC 9(3) VALUE 1.\n"
        "       01  WS-B PIC 9(3) VALUE 0.\n"
        "       PROCEDURE DIVISION.\n"
        "       1000-MAIN.\n"
        "           COMPUTE WS-B = WS-A * 2\n"
        "           STOP RUN.\n"
    )
    analysis = analyze_cobol_project(
        sources=[ProjectSourceInput("DUP.cbl", "PROGRAM", True, SourceFormat.FIXED, "abc", src)]
    )
    extractor = DeterministicRuleExtractor()
    # Duplicate the paragraph statement at identical span to confirm deduplication guard
    prog = analysis.program_irs[0]
    prog.paragraphs[0].statements.append(prog.paragraphs[0].statements[0])
    res = extractor.extract_for_program(
        project_id=uuid.uuid4(),
        program_ir=prog,
        semantic=analysis.semantic_analyses[0],
    )
    assert len(res.rules) == 1
    assert any(d.code == "DUPLICATE_RULE_SKIPPED" for d in res.diagnostics)
