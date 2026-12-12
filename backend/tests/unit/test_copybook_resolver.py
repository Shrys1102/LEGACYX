"""Unit tests for copybook resolution, REPLACING, missing, and circular detection."""

from __future__ import annotations

from app.ingestion.format_detector import SourceFormat
from app.parser.copybook_resolver import resolve_and_expand_copybooks


def test_resolves_nested_copybooks_with_replacing_and_origin_map() -> None:
    files = {
        "src/MAIN.cbl": (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. MAIN.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       COPY CUST REPLACING ==:P:== BY ==WS==.\n"
        ),
        "copybooks/CUST.cpy": (
            "       01  :P:-REC.\n"
            "           COPY SUB.\n"
        ),
        "copybooks/SUB.cpy": (
            "           05  :P:-ID PIC X(10).\n"
        ),
    }

    unit = resolve_and_expand_copybooks(
        entry_file="src/MAIN.cbl",
        files_by_relpath=files,
        source_format=SourceFormat.FIXED,
        copybook_dirs=["copybooks"],
    )

    assert unit.copybook_report.missing_copybooks == []
    assert unit.copybook_report.circular_chains == []
    assert "01  WS-REC." in unit.expanded_source
    assert "05  WS-ID PIC X(10)." in unit.expanded_source

    # Expanded lines from SUB.cpy map back to copybooks/SUB.cpy:1
    sub_origins = [o for o in unit.origin_by_line.values() if o.file == "copybooks/SUB.cpy"]
    assert len(sub_origins) == 1
    assert sub_origins[0].line == 1


def test_detects_missing_copybooks_explicitly() -> None:
    files = {
        "MAIN.cbl": (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. MISS.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       COPY DOESNOTEXIST.\n"
        )
    }
    unit = resolve_and_expand_copybooks(
        entry_file="MAIN.cbl",
        files_by_relpath=files,
        source_format=SourceFormat.FIXED,
    )
    assert unit.copybook_report.missing_copybooks == ["DOESNOTEXIST"]
    assert any(d.code == "MISSING_COPYBOOK" and d.location.line == 5 for d in unit.copybook_report.diagnostics)


def test_detects_circular_copybook_dependencies() -> None:
    files = {
        "MAIN.cbl": (
            "       IDENTIFICATION DIVISION.\n"
            "       PROGRAM-ID. CIRC.\n"
            "       DATA DIVISION.\n"
            "       WORKING-STORAGE SECTION.\n"
            "       COPY A.\n"
        ),
        "A.cpy": "       01 A-FIELD PIC X.\n       COPY B.\n",
        "B.cpy": "       01 B-FIELD PIC X.\n       COPY A.\n",
    }
    unit = resolve_and_expand_copybooks(
        entry_file="MAIN.cbl",
        files_by_relpath=files,
        source_format=SourceFormat.FIXED,
    )
    assert len(unit.copybook_report.circular_chains) == 1
    assert unit.copybook_report.circular_chains[0] == ["MAIN.cbl", "A.cpy", "B.cpy", "A.cpy"]
    assert any(d.code == "CIRCULAR_COPYBOOK" for d in unit.copybook_report.diagnostics)
