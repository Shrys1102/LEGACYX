"""Unit tests for COBOL source format detection and non-destructive normalization."""

from __future__ import annotations

from app.ingestion.format_detector import (
    SourceFormat,
    build_normalized_parse_text,
    compute_line_metrics,
    detect_cobol_format,
)


def test_detects_fixed_format_with_sequence_and_comments() -> None:
    src = (
        "000100 IDENTIFICATION DIVISION.\n"
        "000200* This is a fixed comment\n"
        "000300 PROGRAM-ID. DEMO1.\n"
        "000400\n"
    )
    res = detect_cobol_format(src, "auto")
    assert res.source_format == SourceFormat.FIXED

    metrics = compute_line_metrics(src, res.source_format)
    assert metrics.total_lines == 4
    assert metrics.comment_lines == 1
    assert metrics.blank_lines == 1
    assert metrics.code_lines == 2


def test_detects_free_format_via_directive_and_layout() -> None:
    src = (
        ">>SOURCE FORMAT FREE\n"
        "*> Free format comment\n"
        "IDENTIFICATION DIVISION.\n"
        "PROGRAM-ID. FREEDEMO.\n"
    )
    res = detect_cobol_format(src, "auto")
    assert res.source_format == SourceFormat.FREE
    assert res.detection_method == "DIRECTIVE"

    metrics = compute_line_metrics(src, res.source_format)
    assert metrics.comment_lines == 1
    assert metrics.code_lines == 3


def test_normalized_parse_view_preserves_original_line_numbers() -> None:
    original = "000100 IDENTIFICATION DIVISION.                                         IDENT001\n000200 PROGRAM-ID. DEMO.\n"
    normalized, line_map = build_normalized_parse_text(original, SourceFormat.FIXED)
    assert "IDENT001" not in normalized
    assert "IDENT001" in original  # original string untouched
    assert line_map == {1: 1, 2: 2}
