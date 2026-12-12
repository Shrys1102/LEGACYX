"""Output Capture and Configurable Normalization Service (Phase 7)."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, Field

_KV_TOKEN_RE = re.compile(r"([A-Z][A-Z0-9_-]*)=([^\s]+)")
_NUMBER_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)([+-])?$")


class NormalizationPolicy(BaseModel):
    """Explicit, auditable normalization configuration — never hides meaningful differences."""

    normalize_line_endings: bool = True
    string_padding_mode: Literal["STRICT_FIXED_WIDTH", "TRIM_TRAILING_SPACES"] = "TRIM_TRAILING_SPACES"
    numeric_comparison_mode: Literal["EXACT_SCALE", "CANONICAL_DECIMAL_VALUE"] = "EXACT_SCALE"
    compare_exit_codes: bool = True
    compare_stderr: bool = True
    ignore_timestamp_patterns: list[str] = Field(default_factory=list)


class CapturedProgramOutput(BaseModel):
    """Preserves raw execution output alongside explicitly normalized forms."""

    runtime_target: Literal["COBOL", "JAVA"]
    raw_stdout: str
    raw_stderr: str
    exit_code: int | None = None
    normalized_lines: list[str] = Field(default_factory=list)
    normalized_stderr: str = ""
    extracted_key_values: dict[str, str] = Field(default_factory=dict)
    structured_state: dict[str, Any] = Field(default_factory=dict)
    output_files: dict[str, str] = Field(default_factory=dict)
    normalization_notes: list[str] = Field(default_factory=list)
    output_sha256: str = ""


def parse_cobol_decimal_token(token: str) -> tuple[Decimal | None, int | None, str]:
    """Parse COBOL display numbers including leading zeros and trailing signs ('00042.50', '42.50-')."""
    clean = token.strip()
    m = _NUMBER_RE.match(clean)
    if not m:
        return None, None, clean
    body, trailing_sign = m.group(1), m.group(2)
    if trailing_sign == "-" and not body.startswith(("-", "+")):
        body = "-" + body
    try:
        dec = Decimal(body)
        scale = -dec.as_tuple().exponent if isinstance(dec.as_tuple().exponent, int) and dec.as_tuple().exponent < 0 else 0
        return dec, scale, str(dec)
    except InvalidOperation:
        return None, None, clean


class OutputCaptureService:
    """Normalizes captured stdout/stderr/files while keeping immutable raw outputs."""

    def capture(
        self,
        *,
        runtime_target: Literal["COBOL", "JAVA"],
        raw_stdout: str,
        raw_stderr: str,
        exit_code: int | None,
        policy: NormalizationPolicy | None = None,
        output_files: dict[str, str] | None = None,
    ) -> CapturedProgramOutput:
        cfg = policy or NormalizationPolicy()
        notes: list[str] = []

        stdout_text = raw_stdout
        stderr_text = raw_stderr
        if cfg.normalize_line_endings:
            if "\r\n" in stdout_text:
                notes.append("Normalized CRLF -> LF in stdout.")
            stdout_text = stdout_text.replace("\r\n", "\n")
            stderr_text = stderr_text.replace("\r\n", "\n")

        for pat in cfg.ignore_timestamp_patterns:
            if pat:
                stdout_text = re.sub(pat, "<TIMESTAMP_MASKED>", stdout_text)
                notes.append(f"Applied declared timestamp mask pattern '{pat}'.")

        structured_state: dict[str, Any] = {}
        norm_lines: list[str] = []
        extracted_kv: dict[str, str] = {}

        for raw_line in stdout_text.splitlines():
            if raw_line.startswith("LEGACYX_STATE:"):
                payload = raw_line[len("LEGACYX_STATE:") :].strip()
                try:
                    parsed_state = json.loads(payload)
                    if isinstance(parsed_state, dict):
                        structured_state.update(parsed_state)
                except json.JSONDecodeError:
                    notes.append("Ignored malformed LEGACYX_STATE marker.")
                continue

            line = raw_line.rstrip() if cfg.string_padding_mode == "TRIM_TRAILING_SPACES" else raw_line
            norm_lines.append(line)
            for k, v in _KV_TOKEN_RE.findall(line):
                extracted_kv[k.upper()] = v

        # Normalize numeric formatting inside line-by-line tokens when CANONICAL_DECIMAL_VALUE is allowed,
        # or keep exact scale info for semantic comparator.
        canonical_stdout = "\n".join(norm_lines)
        digest = hashlib.sha256(
            json.dumps(
                {
                    "lines": norm_lines,
                    "stderr": stderr_text.strip(),
                    "exit_code": exit_code,
                    "state": structured_state,
                    "files": output_files or {},
                },
                sort_keys=True,
                default=str,
            ).encode("utf-8")
        ).hexdigest()

        return CapturedProgramOutput(
            runtime_target=runtime_target,
            raw_stdout=raw_stdout,
            raw_stderr=raw_stderr,
            exit_code=exit_code,
            normalized_lines=norm_lines,
            normalized_stderr=stderr_text.strip(),
            extracted_key_values=extracted_kv,
            structured_state=structured_state,
            output_files={
                k: (v.replace("\r\n", "\n") if cfg.normalize_line_endings else v)
                for k, v in (output_files or {}).items()
            },
            normalization_notes=notes,
            output_sha256=digest,
        )
