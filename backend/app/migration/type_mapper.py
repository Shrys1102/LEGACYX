"""COBOL-to-Java 21 Data Type Mapping Registry preserving numeric and string semantics."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import DataTypeCategory
from app.migration.ir import MigrationVariableIR


class TypeMappingRecord(BaseModel):
    """Explicit type mapping decision for a COBOL data item."""

    variable_name: str
    source_pic: str | None = None
    source_usage: str
    source_category: str
    target_java_type: str
    java_import: str | None = None
    conversion_logic: str
    digits: int | None = None
    scale: int | None = None
    length: int | None = None
    signed: bool = False
    is_supported: bool = True
    unsupported_reason: str | None = None
    warnings: list[str] = Field(default_factory=list)


class CobolTypeMapper:
    """Deterministic registry mapping COBOL PIC/USAGE definitions to exact Java 21 types."""

    SUPPORTED_USAGES = {"DISPLAY", "COMP", "COMP-3", "COMP-4", "COMP-5", "BINARY", "PACKED-DECIMAL", "INDEX"}
    UNSUPPORTED_USAGES = {"POINTER", "PROCEDURE-POINTER", "FUNCTION-POINTER", "COMP-1", "COMP-2"}

    def map_variable(self, var: MigrationVariableIR) -> TypeMappingRecord:
        usage = var.usage.upper()
        warnings: list[str] = []

        if usage in self.UNSUPPORTED_USAGES:
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=var.pic_raw,
                source_usage=usage,
                source_category=var.canonical_type,
                target_java_type="Object",
                conversion_logic="UNSUPPORTED_STORAGE_REPRESENTATION",
                signed=var.signed,
                is_supported=False,
                unsupported_reason=f"USAGE {usage} is unsupported for deterministic migration.",
                warnings=[f"Unsupported storage representation USAGE {usage} on {var.name}."],
            )

        if var.redefines:
            warnings.append(
                f"{var.name} REDEFINES {var.redefines}: mapped as distinct field; shared memory overlay semantics are not automatically aliased."
            )

        if var.level == 66:
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=var.pic_raw,
                source_usage=usage,
                source_category=var.canonical_type,
                target_java_type="String",
                conversion_logic="LEVEL_66_RENAMES_UNSUPPORTED",
                is_supported=False,
                unsupported_reason="Level-66 RENAMES grouping cannot be safely aliased in Java.",
                warnings=[f"Level-66 RENAMES '{var.name}' requires manual review."],
            )

        if var.is_group:
            base_type = f"GroupRecord /* {var.name} */"
            if var.occurs_max:
                return TypeMappingRecord(
                    variable_name=var.name,
                    source_pic=None,
                    source_usage=usage,
                    source_category=var.canonical_type,
                    target_java_type="List<Object>",
                    java_import="java.util.List",
                    conversion_logic=f"OCCURS {var.occurs_max} TIMES (1-based index mapped to 0-based List)",
                    warnings=warnings,
                )
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=None,
                source_usage=usage,
                source_category=var.canonical_type,
                target_java_type=base_type,
                conversion_logic="COBOL group hierarchy flattened/modeled as structured fields",
                warnings=warnings,
            )

        cat = var.canonical_type
        if cat == DataTypeCategory.INDEX.value:
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=None,
                source_usage="INDEX",
                source_category=cat,
                target_java_type="int",
                conversion_logic="1-based COBOL table index stored as int",
                signed=False,
                warnings=warnings,
            )

        if cat == DataTypeCategory.NUMERIC_DECIMAL.value:
            digits = var.digits or 9
            scale = var.scale or 2
            if usage in ("COMP-3", "PACKED-DECIMAL"):
                warnings.append("Packed-decimal COMP-3 mapped to exact base-10 BigDecimal; binary byte layout not emulated.")
            target = "BigDecimal"
            if var.occurs_max:
                target = "List<BigDecimal>"
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=var.pic_raw,
                source_usage=usage,
                source_category=cat,
                target_java_type=target,
                java_import="java.math.BigDecimal",
                conversion_logic=(
                    f"Exact base-10 BigDecimal(digits={digits}, scale={scale}, signed={var.signed}) "
                    f"via CobolDecimal (HALF_UP when ROUNDED, DOWN truncation otherwise)"
                ),
                digits=digits,
                scale=scale,
                signed=var.signed,
                warnings=warnings,
            )

        if cat == DataTypeCategory.NUMERIC_INTEGER.value:
            digits = var.digits or 4
            if digits <= 9:
                java_t = "int"
                imp = None
            elif digits <= 18:
                java_t = "long"
                imp = None
            else:
                java_t = "BigDecimal"
                imp = "java.math.BigDecimal"
            if var.occurs_max:
                java_t = f"List<{'Integer' if java_t == 'int' else ('Long' if java_t == 'long' else java_t)}>"
                imp = "java.util.List"
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=var.pic_raw,
                source_usage=usage,
                source_category=cat,
                target_java_type=java_t,
                java_import=imp,
                conversion_logic=f"Integer(digits={digits}, signed={var.signed}) with CobolDecimal/PIC width enforcement",
                digits=digits,
                scale=0,
                signed=var.signed,
                warnings=warnings,
            )

        if cat in (DataTypeCategory.ALPHANUMERIC.value, DataTypeCategory.ALPHABETIC.value):
            length = var.length or 1
            java_t = "List<String>" if var.occurs_max else "String"
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=var.pic_raw,
                source_usage=usage,
                source_category=cat,
                target_java_type=java_t,
                java_import="java.util.List" if var.occurs_max else None,
                conversion_logic=f"Fixed-width String(length={length}) via CobolString.fixedWidth",
                length=length,
                warnings=warnings,
            )

        if cat == DataTypeCategory.EDITED.value:
            length = var.length or 12
            warnings.append(f"Numeric-edited PIC '{var.pic_raw}' mapped to String formatting helper.")
            return TypeMappingRecord(
                variable_name=var.name,
                source_pic=var.pic_raw,
                source_usage=usage,
                source_category=cat,
                target_java_type="String",
                conversion_logic=f"Edited display string(length={length})",
                length=length,
                signed=var.signed,
                warnings=warnings,
            )

        return TypeMappingRecord(
            variable_name=var.name,
            source_pic=var.pic_raw,
            source_usage=usage,
            source_category=cat,
            target_java_type="String",
            conversion_logic="Fallback String representation (verify PIC clause)",
            is_supported=False,
            unsupported_reason=f"Unrecognized data category '{cat}' for '{var.name}'.",
            warnings=[f"Unrecognized PIC/type for {var.name}."],
        )
