"""Regression tests exercising the COBOL Intelligence Engine across all sample fixtures."""

from __future__ import annotations

import hashlib
from pathlib import Path

from app.analyzer.ir_schemas import IR_VERSION, DataTypeCategory
from app.analyzer.orchestrator import ProjectSourceInput, analyze_cobol_project
from app.ingestion.format_detector import detect_cobol_format
from app.ingestion.service import classify_cobol_source

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "legacy_samples"


def _load_sample_inputs() -> list[ProjectSourceInput]:
    inputs: list[ProjectSourceInput] = []
    for file_path in sorted(SAMPLES_DIR.rglob("*")):
        if not file_path.is_file() or file_path.suffix.lower() not in (".cbl", ".cob", ".cobol", ".cpy"):
            continue
        rel = str(file_path.relative_to(SAMPLES_DIR)).replace("\\", "/")
        raw = file_path.read_bytes()
        text = raw.decode("utf-8")
        fmt = detect_cobol_format(text, "auto").source_format
        classification, is_main, _ = classify_cobol_source(rel, text)
        inputs.append(
            ProjectSourceInput(
                relative_path=rel,
                classification=classification,
                is_probable_main_program=is_main,
                source_format=fmt,
                sha256=hashlib.sha256(raw).hexdigest(),
                content=text,
            )
        )
    return inputs


def test_full_sample_corpus_parsing_ir_semantics_and_graph() -> None:
    sources = _load_sample_inputs()
    assert len(sources) >= 13

    bundle = analyze_cobol_project(
        sources=sources,
        copybook_dirs=["payroll", "copybook_demo"],
    )

    # JSON serialization & IR version contract
    serialized = bundle.model_dump_json()
    assert f'"ir_version":"{IR_VERSION}"' in serialized

    ir_by_id = {p.metadata.program_id: p for p in bundle.program_irs}
    sem_by_id = {s.program_id: s for s in bundle.semantic_analyses}

    # 1. Clean programs have zero undefined identifiers and AUTO_MIGRATABLE status
    for pid in ("ARITH01", "BANKINT", "EVALBR", "COPYMAIN", "FILEPROC", "INVUPD", "LOOPPROC", "NESTEDIF", "PAYCALC"):
        assert pid in ir_by_id
        assert sem_by_id[pid].supportability_tier == "AUTO_MIGRATABLE"
        assert sem_by_id[pid].undefined_identifiers == []

    # 2. Decimal PIC clauses, COMP-3, OCCURS, REDEFINES, RENAMES, INDEXED BY
    dec = ir_by_id["DECPREC"]
    vars_by_name = {d.name: d for d in dec.data_items}
    assert vars_by_name["WS-LEDGER-BALANCE"].canonical_type == DataTypeCategory.NUMERIC_DECIMAL
    assert vars_by_name["WS-LEDGER-BALANCE"].scale == 2
    assert vars_by_name["WS-LEDGER-BALANCE"].signed is True
    assert vars_by_name["WS-LEDGER-BALANCE"].usage == "COMP-3"
    assert vars_by_name["WS-DATE-PARTS"].redefines == "WS-RAW-DATE"
    assert vars_by_name["WS-YEAR-MONTH"].renames_target == "WS-YEAR"
    assert vars_by_name["WS-ITEM-ENTRY"].occurs_max == 5
    assert vars_by_name["WS-TBL-IDX"].canonical_type == DataTypeCategory.INDEX

    # 3. Copybook source mapping preserved on PAYCALC -> PAYREC.cpy
    pay = ir_by_id["PAYCALC"]
    pay_vars = {d.name: d for d in pay.data_items}
    assert pay_vars["EMP-HOURS-WORKED"].source_span.file == "payroll/PAYREC.cpy"
    assert pay_vars["EMP-FULL-TIME"] if "EMP-FULL-TIME" in pay_vars else any(
        c.name == "EMP-FULL-TIME" for c in pay_vars["EMP-STATUS"].conditions_88
    )

    # 4. File descriptors extracted on FILEPROC
    fileproc = ir_by_id["FILEPROC"]
    assert len(fileproc.files) == 2
    assert {f.logical_name for f in fileproc.files} == {"TRANS-FILE", "REPORT-FILE"}

    # 5. Multiple sections & paragraphs on MULTIPARA
    multi = ir_by_id["MULTIPARA"]
    assert [s.name for s in multi.sections] == ["MAIN-SECTION", "PROCESSING-SECTION"]
    assert len(multi.paragraphs) == 5
    assert sem_by_id["MULTIPARA"].supportability_tier == "PARTIAL_STUB_REQUIRED"

    # 6. Invalid syntax emits PARSER_SYNTAX_ERROR and SYNTAX_ERROR tier
    assert sem_by_id["BADSYNTAX"].supportability_tier == "SYNTAX_ERROR"
    assert any(
        d.code == "PARSER_SYNTAX_ERROR" and d.location.file == "invalid/BADSYNTAX.cbl"
        for d in bundle.diagnostics
    )

    # 7. Unsupported constructs (EXEC CICS, ALTER, EXEC SQL) explicitly reported
    assert sem_by_id["CICSTEST"].supportability_tier == "UNSUPPORTED"
    cics_verbs = {f.verb for f in sem_by_id["CICSTEST"].construct_findings}
    assert {"EXEC CICS", "ALTER", "EXEC SQL"}.issubset(cics_verbs)

    # 8. Dependency graph edges
    edge_pairs = {(e.source, e.relationship_type, e.target) for e in bundle.dependency_graph.edges}
    assert ("PROG:PAYCALC", "COPY", "COPY:payroll/PAYREC.cpy") in edge_pairs
    assert ("PROG:COPYMAIN", "COPY", "COPY:copybook_demo/CUSTREC.cpy") in edge_pairs
    assert ("COPY:copybook_demo/CUSTREC.cpy", "COPY", "COPY:copybook_demo/ADDR.cpy") in edge_pairs
    assert ("PROG:DECPREC", "CALL", "EXT_PROG:AUDITLOG") in edge_pairs
    assert ("PROG:FILEPROC", "FILE_IO", "FILE:TRANS-FILE") in edge_pairs
    assert ("PROG:CICSTEST", "EXTERNAL_INTERFACE", "SUBSYS:EXEC_CICS") in edge_pairs
