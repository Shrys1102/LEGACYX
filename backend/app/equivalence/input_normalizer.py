"""Shared Input Normalization & Representation Audit Service (Phase 6)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field

from app.migration.ir import MigrationUnitIR, MigrationVariableIR
from app.testing.generator import GeneratedTestCase


class NormalizedInputPackage(BaseModel):
    """Explicit canonical vs runtime-specific representations delivered to COBOL & Java."""

    test_id: str
    program_id: str
    canonical_inputs: dict[str, str] = Field(default_factory=dict)
    input_encoding: str = "UTF-8"
    cobol_stdin: str = ""
    cobol_field_overrides: dict[str, str] = Field(default_factory=dict)
    cobol_file_inputs: dict[str, str] = Field(default_factory=dict)
    java_stdin: str = ""
    java_field_overrides: dict[str, str] = Field(default_factory=dict)
    java_file_inputs: dict[str, str] = Field(default_factory=dict)
    transformations_applied: list[str] = Field(default_factory=list)


def _format_fixed_pic_number(raw: str, var: MigrationVariableIR, audit: list[str]) -> tuple[str, str]:
    """Return (cobol_literal, java_decimal_or_int_literal) preserving PIC width/sign/scale."""
    scale = var.scale or 0
    digits = var.digits or 9
    try:
        dec = Decimal(raw.strip())
    except InvalidOperation:
        audit.append(f"{var.name}: Non-numeric literal '{raw}' passed verbatim as invalid probe.")
        return raw.strip(), raw.strip()

    if not var.signed and dec < 0:
        audit.append(f"{var.name}: Negative input '{dec}' stripped of sign for unsigned PIC {var.pic_raw}.")
        dec = abs(dec)

    quant = Decimal("1") if scale == 0 else Decimal(f"1e-{scale}")
    rounded = dec.quantize(quant)
    if rounded != dec:
        audit.append(f"{var.name}: Quantized '{dec}' -> '{rounded}' to match scale={scale}.")

    # Limit to integer digits capacity so COBOL PIC literal matches Java CobolDecimal.assign
    int_cap = max(1, digits - scale)
    sign_prefix = "-" if (var.signed and rounded < 0) else ""
    abs_val = abs(rounded)
    parts = str(abs_val).split(".")
    whole = parts[0][-int_cap:]
    if len(parts[0]) > int_cap:
        audit.append(f"{var.name}: Input magnitude truncated to {int_cap} integer digits for PIC {var.pic_raw}.")
    frac = f".{parts[1]}" if len(parts) > 1 and scale > 0 else ""
    canonical_str = f"{sign_prefix}{whole}{frac}"
    return canonical_str, canonical_str


def _format_fixed_pic_string(raw: str, var: MigrationVariableIR, audit: list[str]) -> tuple[str, str]:
    length = var.length or max(1, len(raw))
    if len(raw) > length:
        audit.append(f"{var.name}: Truncated alphanumeric input len={len(raw)} -> {length}.")
    fixed = raw[:length].ljust(length, " ")
    return fixed, fixed


class InputNormalizationService:
    """Translates canonical JSON test cases into exact equivalent COBOL & Java runtime representations."""

    def normalize(
        self,
        *,
        test_case: GeneratedTestCase,
        unit: MigrationUnitIR | None,
    ) -> NormalizedInputPackage:
        audit: list[str] = []
        var_map = {v.name: v for v in unit.variables} if unit else {}

        cobol_fields: dict[str, str] = {}
        java_fields: dict[str, str] = {}

        for name, raw_val in test_case.input_values.items():
            up = name.strip().upper()
            v = var_map.get(up)
            if v is None:
                cobol_fields[up] = str(raw_val)
                java_fields[up] = str(raw_val)
                continue

            if v.canonical_type in ("NUMERIC_INTEGER", "NUMERIC_DECIMAL"):
                c_val, j_val = _format_fixed_pic_number(str(raw_val), v, audit)
                cobol_fields[up] = c_val
                java_fields[up] = j_val
            else:
                c_val, j_val = _format_fixed_pic_string(str(raw_val), v, audit)
                cobol_fields[up] = c_val
                java_fields[up] = j_val

        # Normalize line endings to \n consistently across stdin and file inputs
        normalized_stdin_lines = [line.replace("\r\n", "\n").rstrip("\r") for line in test_case.stdin_lines]
        stdin_blob = "\n".join(normalized_stdin_lines) + ("\n" if normalized_stdin_lines else "")
        if any("\r" in line for line in test_case.stdin_lines):
            audit.append("Line endings normalized CRLF -> LF across stdin stream.")

        norm_files: dict[str, str] = {}
        for fname, content in test_case.file_inputs.items():
            cleaned = content.replace("\r\n", "\n")
            if cleaned != content:
                audit.append(f"File '{fname}': line endings normalized CRLF -> LF.")
            norm_files[fname] = cleaned

        return NormalizedInputPackage(
            test_id=test_case.test_id,
            program_id=test_case.program_id,
            canonical_inputs=dict(test_case.input_values),
            input_encoding=test_case.input_encoding,
            cobol_stdin=stdin_blob,
            cobol_field_overrides=cobol_fields,
            cobol_file_inputs=norm_files,
            java_stdin=stdin_blob,
            java_field_overrides=java_fields,
            java_file_inputs=norm_files,
            transformations_applied=audit,
        )
