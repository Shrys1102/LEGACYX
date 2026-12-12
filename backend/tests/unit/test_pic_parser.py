"""Unit tests for deterministic COBOL PICTURE clause analyzer."""

from __future__ import annotations

from app.analyzer.ir_schemas import DataTypeCategory
from app.analyzer.pic_parser import analyze_pic_clause


def test_pic_parser_handles_integer_decimal_alphanumeric_and_edited() -> None:
    int_pic = analyze_pic_clause("9(05)")
    assert int_pic.canonical_type == DataTypeCategory.NUMERIC_INTEGER
    assert int_pic.digits == 5
    assert int_pic.scale == 0
    assert int_pic.signed is False

    dec_pic = analyze_pic_clause("S9(07)V99", usage="COMP-3")
    assert dec_pic.canonical_type == DataTypeCategory.NUMERIC_DECIMAL
    assert dec_pic.digits == 9
    assert dec_pic.scale == 2
    assert dec_pic.signed is True

    alpha_pic = analyze_pic_clause("X(25)")
    assert alpha_pic.canonical_type == DataTypeCategory.ALPHANUMERIC
    assert alpha_pic.length == 25

    edited_pic = analyze_pic_clause("ZZZ,ZZ9.99-")
    assert edited_pic.canonical_type == DataTypeCategory.EDITED
    assert edited_pic.signed is True

    grp = analyze_pic_clause(None, is_group=True)
    assert grp.canonical_type == DataTypeCategory.GROUP
