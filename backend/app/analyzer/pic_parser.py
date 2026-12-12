"""Deterministic COBOL PICTURE (PIC) and USAGE analyzer."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.analyzer.ir_schemas import DataTypeCategory

_REPEAT_RE = re.compile(r"([A-Z9SVXZPB0/*+,.\-$])\((\d+)\)", re.IGNORECASE)


@dataclass(frozen=True)
class PicAnalysis:
    """Normalized numeric precision, decimal scale, length, and canonical type."""

    canonical_type: DataTypeCategory
    digits: int | None
    scale: int | None
    length: int | None
    signed: bool


def _expand_pic(pic_raw: str) -> str:
    cleaned = pic_raw.strip().upper()
    if cleaned.startswith("IS "):
        cleaned = cleaned[3:].strip()
    return _REPEAT_RE.sub(lambda m: m.group(1) * int(m.group(2)), cleaned)


def analyze_pic_clause(pic_raw: str | None, usage: str = "DISPLAY", is_group: bool = False) -> PicAnalysis:
    """Parse a COBOL PIC string into deterministic precision, scale, and type metadata."""
    usage_upper = usage.upper()
    if usage_upper in ("INDEX",):
        return PicAnalysis(DataTypeCategory.INDEX, None, None, None, False)
    if usage_upper in ("POINTER", "PROCEDURE-POINTER", "FUNCTION-POINTER"):
        return PicAnalysis(DataTypeCategory.POINTER, None, None, None, False)

    if is_group or not pic_raw:
        return PicAnalysis(DataTypeCategory.GROUP if is_group else DataTypeCategory.UNKNOWN, None, None, None, False)

    expanded = _expand_pic(pic_raw)
    signed = "S" in expanded or "+" in expanded or "-" in expanded or "CR" in expanded or "DB" in expanded

    # Edited numeric or alphanumeric (Z, *, $, B, /, 0, comma, period editing)
    if any(ch in expanded for ch in ("Z", "*", "$", ",", "/", "B")) or (
        "." in expanded and "9" in expanded
    ):
        return PicAnalysis(
            canonical_type=DataTypeCategory.EDITED,
            digits=expanded.count("9") + expanded.count("Z"),
            scale=None,
            length=len(expanded.replace("S", "").replace("V", "")),
            signed=signed,
        )

    if "X" in expanded:
        length = expanded.count("X") + expanded.count("A") + expanded.count("9")
        return PicAnalysis(DataTypeCategory.ALPHANUMERIC, None, None, length, False)

    if "A" in expanded and "9" not in expanded:
        length = expanded.count("A")
        return PicAnalysis(DataTypeCategory.ALPHABETIC, None, None, length, False)

    if "9" in expanded or "P" in expanded:
        core = expanded.replace("S", "")
        if "V" in core:
            int_part, frac_part = core.split("V", 1)
            int_digits = int_part.count("9") + int_part.count("P")
            scale = frac_part.count("9") + frac_part.count("P")
            total_digits = int_digits + scale
            return PicAnalysis(
                canonical_type=DataTypeCategory.NUMERIC_DECIMAL,
                digits=total_digits,
                scale=scale,
                length=total_digits,
                signed=signed,
            )
        total_digits = core.count("9") + core.count("P")
        return PicAnalysis(
            canonical_type=DataTypeCategory.NUMERIC_INTEGER,
            digits=total_digits,
            scale=0,
            length=total_digits,
            signed=signed,
        )

    return PicAnalysis(DataTypeCategory.UNKNOWN, None, None, len(expanded), signed)
