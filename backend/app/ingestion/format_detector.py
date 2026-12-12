"""COBOL source format detection, line classification, and non-destructive normalization."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

_SOURCE_DIRECTIVE_RE = re.compile(r"^\s*>>\s*SOURCE\s+(?:FORMAT\s+)?(?:IS\s+)?(FREE|FIXED)\b", re.IGNORECASE)
_FIXED_SEQ_RE = re.compile(r"^\d{6}")
_DIVISION_COL1_RE = re.compile(r"^(?:IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b", re.IGNORECASE)


class SourceFormat(str, Enum):
    FIXED = "FIXED"
    FREE = "FREE"


@dataclass(frozen=True)
class FormatDetectionResult:
    """Detected COBOL source format and whether it was explicit or heuristic."""

    source_format: SourceFormat
    detection_method: str  # "EXPLICIT" | "DIRECTIVE" | "HEURISTIC"
    confidence: float


@dataclass(frozen=True)
class LineMetrics:
    """Line-level counts preserving original comments and blank lines."""

    total_lines: int
    code_lines: int
    comment_lines: int
    blank_lines: int


def decode_source_bytes(raw: bytes) -> tuple[str, str]:
    """Decode uploaded source bytes without losing characters."""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            return text, ("utf-8" if enc == "utf-8-sig" else enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace"), "latin-1"


def detect_cobol_format(text: str, requested_format: str = "auto") -> FormatDetectionResult:
    """Detect FIXED vs FREE COBOL source format without mutating original source."""
    req = requested_format.strip().lower()
    if req == "fixed":
        return FormatDetectionResult(SourceFormat.FIXED, "EXPLICIT", 1.0)
    if req == "free":
        return FormatDetectionResult(SourceFormat.FREE, "EXPLICIT", 1.0)

    lines = text.splitlines()
    for line in lines[:40]:
        match = _SOURCE_DIRECTIVE_RE.match(line)
        if match:
            fmt = SourceFormat.FREE if match.group(1).upper() == "FREE" else SourceFormat.FIXED
            return FormatDetectionResult(fmt, "DIRECTIVE", 1.0)

    fixed_signals = 0
    free_signals = 0

    for line in lines[:120]:
        if not line.strip():
            continue
        stripped = line.lstrip()
        if stripped.startswith("*>"):
            free_signals += 3
            continue
        if _DIVISION_COL1_RE.match(line):
            free_signals += 4
            continue
        if len(line) >= 7:
            indicator = line[6]
            seq_area = line[:6]
            if indicator in ("*", "/") and (seq_area.isspace() or _FIXED_SEQ_RE.match(seq_area)):
                fixed_signals += 3
                continue
            if _FIXED_SEQ_RE.match(seq_area) and indicator in (" ", "-", "D", "d"):
                fixed_signals += 3
                continue
            if seq_area.isspace() and indicator in (" ", "-", "*", "/"):
                fixed_signals += 1
                continue
        if len(line) - len(stripped) < 6 and not stripped[0].isdigit():
            free_signals += 2

    if free_signals > fixed_signals:
        return FormatDetectionResult(SourceFormat.FREE, "HEURISTIC", 0.85)
    return FormatDetectionResult(SourceFormat.FIXED, "HEURISTIC", 0.85 if fixed_signals > 0 else 0.7)


def compute_line_metrics(text: str, source_format: SourceFormat) -> LineMetrics:
    """Count total, code, comment, and blank lines without altering original text."""
    lines = text.splitlines()
    total = len(lines)
    blank = 0
    comments = 0
    code = 0

    for line in lines:
        if not line.strip():
            blank += 1
            continue
        if source_format == SourceFormat.FIXED:
            if line[:6].isdigit() and not line[6:72].strip():
                blank += 1
                continue
            if len(line) >= 7 and line[6] in ("*", "/"):
                comments += 1
                continue
            if line.lstrip().startswith("*>"):
                comments += 1
                continue
        else:
            if line.lstrip().startswith("*>"):
                comments += 1
                continue
        code += 1

    return LineMetrics(
        total_lines=total,
        code_lines=code,
        comment_lines=comments,
        blank_lines=blank,
    )


def build_normalized_parse_text(text: str, source_format: SourceFormat) -> tuple[str, dict[int, int]]:
    """Build a separate normalized representation preserving 1-based line numbers.

    Original source files on disk remain completely untouched and immutable.
    Returns (normalized_text, {normalized_line_no: original_line_no}).
    """
    raw_lines = text.splitlines()
    normalized_lines: list[str] = []
    line_map: dict[int, int] = {}

    for idx, line in enumerate(raw_lines, start=1):
        line_map[idx] = idx
        clean = line.rstrip("\r")
        if source_format == SourceFormat.FIXED:
            # Strip sequence area (1-6) and identification area (73+) only in normalized view
            # while keeping a clean 7-char prefix so column alignment stays deterministic.
            if len(clean) > 72:
                clean = clean[:72]
        normalized_lines.append(clean)

    return "\n".join(normalized_lines) + ("\n" if text.endswith("\n") else ""), line_map
