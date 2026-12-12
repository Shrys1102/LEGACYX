"""Unit tests for COBOL-to-Java Type Mapping Registry."""

from __future__ import annotations

from app.analyzer.ir_schemas import DataTypeCategory, SourceSpan
from app.migration.ir import MigrationVariableIR
from app.migration.type_mapper import CobolTypeMapper


def _var(name: str, cat: DataTypeCategory, **kwargs) -> MigrationVariableIR:
    return MigrationVariableIR(
        id="DATA-1",
        name=name,
        level=kwargs.get("level", 5),
        section="WORKING-STORAGE",
        is_group=kwargs.get("is_group", False),
        pic_raw=kwargs.get("pic_raw"),
        canonical_type=cat.value,
        digits=kwargs.get("digits"),
        scale=kwargs.get("scale"),
        length=kwargs.get("length"),
        signed=kwargs.get("signed", False),
        usage=kwargs.get("usage", "DISPLAY"),
        occurs_max=kwargs.get("occurs_max"),
        redefines=kwargs.get("redefines"),
        source_span=SourceSpan(file="TEST.cbl", start_line=1, end_line=1),
    )


def test_type_mapper_preserves_bigdecimal_precision_and_flags_unsupported() -> None:
    mapper = CobolTypeMapper()

    dec = mapper.map_variable(_var("WS-AMT", DataTypeCategory.NUMERIC_DECIMAL, pic_raw="S9(7)V99", digits=9, scale=2, signed=True, usage="COMP-3"))
    assert dec.target_java_type == "BigDecimal"
    assert dec.scale == 2
    assert dec.signed is True
    assert dec.is_supported is True
    assert any("COMP-3" in w for w in dec.warnings)

    i_small = mapper.map_variable(_var("WS-CNT", DataTypeCategory.NUMERIC_INTEGER, pic_raw="9(4)", digits=4, scale=0))
    assert i_small.target_java_type == "int"

    i_large = mapper.map_variable(_var("WS-BIG", DataTypeCategory.NUMERIC_INTEGER, pic_raw="9(12)", digits=12, scale=0))
    assert i_large.target_java_type == "long"

    alpha = mapper.map_variable(_var("WS-NAME", DataTypeCategory.ALPHANUMERIC, pic_raw="X(20)", length=20))
    assert alpha.target_java_type == "String"

    occ = mapper.map_variable(_var("WS-LIST", DataTypeCategory.NUMERIC_DECIMAL, pic_raw="9(5)V99", digits=7, scale=2, occurs_max=5))
    assert occ.target_java_type == "List<BigDecimal>"

    redef = mapper.map_variable(_var("WS-OVERLAY", DataTypeCategory.GROUP, is_group=True, redefines="WS-RAW"))
    assert any("REDEFINES" in w for w in redef.warnings)

    ptr = mapper.map_variable(_var("WS-PTR", DataTypeCategory.POINTER, usage="POINTER"))
    assert ptr.is_supported is False
    assert ptr.unsupported_reason is not None

    ren = mapper.map_variable(_var("WS-REN", DataTypeCategory.UNKNOWN, level=66))
    assert ren.is_supported is False
