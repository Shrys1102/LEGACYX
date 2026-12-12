"""Output Comparison Engine & Semantic Equivalence Engine (Phase 8).

Uses exact base-10 Decimal arithmetic (never float epsilon tolerances).
Never classifies compilation failure or unavailable tooling as business logic pass/fail.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.equivalence.output_normalizer import (
    CapturedProgramOutput,
    NormalizationPolicy,
    OutputCaptureService,
    parse_cobol_decimal_token,
)
from app.equivalence.runners import SandboxExecutionResult


class ComparisonItem(BaseModel):
    """Single channel/field comparison between COBOL baseline and Java target."""

    comparison_type: Literal[
        "EXIT_CODE",
        "STDOUT_LINE",
        "KEY_VALUE_NUMERIC",
        "DECIMAL_SCALE",
        "STDERR",
        "OUTPUT_FILE",
        "RECORD_COUNT",
        "STRUCTURED_STATE",
        "ERROR_BEHAVIOR",
    ]
    field_or_channel: str
    cobol_value: str | None = None
    java_value: str | None = None
    comparison_policy: str
    expected_result: str
    actual_result: str
    difference: str | None = None
    passed: bool


class TestComparisonVerdict(BaseModel):
    """Exact differential equivalence outcome for one test vector."""

    test_id: str
    program_id: str
    outcome: Literal["EQUIVALENT", "NOT_EQUIVALENT", "INCONCLUSIVE"]
    inconclusive_reason: str | None = None
    mismatch_categories: list[str] = Field(default_factory=list)
    comparisons: list[ComparisonItem] = Field(default_factory=list)
    cobol_captured: CapturedProgramOutput | None = None
    java_captured: CapturedProgramOutput | None = None
    summary: str


class SemanticComparisonEngine:
    """Compares observable COBOL and Java outputs with exact Decimal & formatting contracts."""

    def __init__(self, capture_service: OutputCaptureService | None = None) -> None:
        self._capture = capture_service or OutputCaptureService()

    def compare(
        self,
        *,
        cobol_exec: SandboxExecutionResult,
        java_exec: SandboxExecutionResult,
        policy: NormalizationPolicy | None = None,
        expected_error_or_overflow: bool = False,
    ) -> TestComparisonVerdict:
        cfg = policy or NormalizationPolicy()
        test_id = cobol_exec.test_id
        program_id = cobol_exec.program_id

        # 1. Explicit guard: Tooling unavailability or compilation failures are ALWAYS INCONCLUSIVE
        if cobol_exec.status == "TOOLING_UNAVAILABLE" or java_exec.status == "TOOLING_UNAVAILABLE":
            return TestComparisonVerdict(
                test_id=test_id,
                program_id=program_id,
                outcome="INCONCLUSIVE",
                inconclusive_reason="TOOLING_UNAVAILABLE",
                summary="Execution skipped: sandbox Docker/compiler tooling unavailable on host.",
            )

        if cobol_exec.status == "COMPILATION_FAILED" or java_exec.status == "COMPILATION_FAILED":
            reason = (
                "COBOL_COMPILATION_FAILED"
                if cobol_exec.status == "COMPILATION_FAILED"
                else "JAVA_COMPILATION_FAILED"
            )
            return TestComparisonVerdict(
                test_id=test_id,
                program_id=program_id,
                outcome="INCONCLUSIVE",
                inconclusive_reason=reason,
                summary=f"Verification incomplete due to compilation failure ({reason}); not counted as logic equivalence or mismatch.",
            )

        if cobol_exec.status == "TIMEOUT" and java_exec.status == "TIMEOUT":
            return TestComparisonVerdict(
                test_id=test_id,
                program_id=program_id,
                outcome="INCONCLUSIVE",
                inconclusive_reason="TIMEOUT",
                summary="Both runtimes timed out in isolated containers.",
            )

        if cobol_exec.status == "TIMEOUT" or java_exec.status == "TIMEOUT":
            return TestComparisonVerdict(
                test_id=test_id,
                program_id=program_id,
                outcome="NOT_EQUIVALENT",
                mismatch_categories=["TIMEOUT_DIVERGENCE"],
                summary="Only one runtime timed out while the other terminated.",
            )

        c_cap = self._capture.capture(
            runtime_target="COBOL",
            raw_stdout=cobol_exec.raw_stdout,
            raw_stderr=cobol_exec.raw_stderr,
            exit_code=cobol_exec.exit_code,
            policy=cfg,
            output_files=cobol_exec.output_files,
        )
        j_cap = self._capture.capture(
            runtime_target="JAVA",
            raw_stdout=java_exec.raw_stdout,
            raw_stderr=java_exec.raw_stderr,
            exit_code=java_exec.exit_code,
            policy=cfg,
            output_files=java_exec.output_files,
        )

        comparisons: list[ComparisonItem] = []
        mismatches: list[str] = []

        # 2. Execution failure handling (unless both validly aborted identically when error expected)
        if (cobol_exec.status == "EXECUTION_FAILED") != (java_exec.status == "EXECUTION_FAILED"):
            mismatches.append("EXIT_CODE_MISMATCH")
            mismatches.append("RUNTIME_EXCEPTION")
            comparisons.append(
                ComparisonItem(
                    comparison_type="ERROR_BEHAVIOR",
                    field_or_channel="runtime_status",
                    cobol_value=f"{cobol_exec.status} (rc={cobol_exec.exit_code})",
                    java_value=f"{java_exec.status} (rc={java_exec.exit_code})",
                    comparison_policy="EXACT_EXECUTION_OUTCOME",
                    expected_result=f"{cobol_exec.status}",
                    actual_result=f"{java_exec.status}",
                    difference="Runtime crash/non-zero exit asymmetry",
                    passed=False,
                )
            )
            return TestComparisonVerdict(
                test_id=test_id,
                program_id=program_id,
                outcome="NOT_EQUIVALENT",
                mismatch_categories=mismatches,
                comparisons=comparisons,
                cobol_captured=c_cap,
                java_captured=j_cap,
                summary="Runtime execution failure mismatch between COBOL and Java.",
            )

        if cobol_exec.status == "EXECUTION_FAILED" and java_exec.status == "EXECUTION_FAILED" and not expected_error_or_overflow:
            return TestComparisonVerdict(
                test_id=test_id,
                program_id=program_id,
                outcome="INCONCLUSIVE",
                inconclusive_reason="EXECUTION_FAILED",
                cobol_captured=c_cap,
                java_captured=j_cap,
                summary="Unexpected runtime execution failure on both runtimes; requires harness inspection.",
            )

        # 3. Exit code comparison
        if cfg.compare_exit_codes:
            rc_ok = c_cap.exit_code == j_cap.exit_code
            if not rc_ok:
                mismatches.append("EXIT_CODE_MISMATCH")
            comparisons.append(
                ComparisonItem(
                    comparison_type="EXIT_CODE",
                    field_or_channel="process_exit_code",
                    cobol_value=str(c_cap.exit_code),
                    java_value=str(j_cap.exit_code),
                    comparison_policy="STRICT_INTEGER_EQUALITY",
                    expected_result=str(c_cap.exit_code),
                    actual_result=str(j_cap.exit_code),
                    difference=None if rc_ok else f"delta={ (j_cap.exit_code or 0) - (c_cap.exit_code or 0) }",
                    passed=rc_ok,
                )
            )

        # 4. Record count / line count comparison
        cnt_ok = len(c_cap.normalized_lines) == len(j_cap.normalized_lines)
        if not cnt_ok:
            mismatches.append("RECORD_COUNT_MISMATCH")
        comparisons.append(
            ComparisonItem(
                comparison_type="RECORD_COUNT",
                field_or_channel="stdout_line_count",
                cobol_value=str(len(c_cap.normalized_lines)),
                java_value=str(len(j_cap.normalized_lines)),
                comparison_policy="EXACT_LINE_COUNT",
                expected_result=str(len(c_cap.normalized_lines)),
                actual_result=str(len(j_cap.normalized_lines)),
                difference=None if cnt_ok else f"COBOL {len(c_cap.normalized_lines)} lines vs Java {len(j_cap.normalized_lines)} lines",
                passed=cnt_ok,
            )
        )

        # 5. Structured numeric key-value & exact Decimal comparison
        all_keys = sorted(set(c_cap.extracted_key_values.keys()) | set(j_cap.extracted_key_values.keys()))
        for key in all_keys:
            c_tok = c_cap.extracted_key_values.get(key)
            j_tok = j_cap.extracted_key_values.get(key)
            if c_tok is None or j_tok is None:
                mismatches.append("CONTROL_FLOW_DIFF")
                comparisons.append(
                    ComparisonItem(
                        comparison_type="KEY_VALUE_NUMERIC",
                        field_or_channel=key,
                        cobol_value=c_tok,
                        java_value=j_tok,
                        comparison_policy=cfg.numeric_comparison_mode,
                        expected_result=str(c_tok),
                        actual_result=str(j_tok),
                        difference="Missing output key in one runtime",
                        passed=False,
                    )
                )
                continue

            c_dec, c_scale, c_norm = parse_cobol_decimal_token(c_tok)
            j_dec, j_scale, j_norm = parse_cobol_decimal_token(j_tok)
            if c_dec is not None and j_dec is not None:
                val_eq = c_dec == j_dec
                scale_eq = (c_scale == j_scale) if cfg.numeric_comparison_mode == "EXACT_SCALE" else True
                passed = val_eq and scale_eq
                if not passed:
                    delta = j_dec - c_dec
                    if abs(delta) <= Decimal("0.01"):
                        mismatches.append("DECIMAL_ROUNDING_MISMATCH")
                    else:
                        mismatches.append("TRUNCATION_DIFF")
                comparisons.append(
                    ComparisonItem(
                        comparison_type="DECIMAL_SCALE" if val_eq and not scale_eq else "KEY_VALUE_NUMERIC",
                        field_or_channel=key,
                        cobol_value=c_tok,
                        java_value=j_tok,
                        comparison_policy=cfg.numeric_comparison_mode,
                        expected_result=f"{c_norm} (scale={c_scale})",
                        actual_result=f"{j_norm} (scale={j_scale})",
                        difference=None if passed else f"diff={j_dec - c_dec}, scale={c_scale} vs {j_scale}",
                        passed=passed,
                    )
                )
            else:
                str_ok = c_tok == j_tok
                if not str_ok:
                    mismatches.append("STRING_PADDING_DIFF" if c_tok.strip() == j_tok.strip() else "CONTROL_FLOW_DIFF")
                comparisons.append(
                    ComparisonItem(
                        comparison_type="STDOUT_LINE",
                        field_or_channel=key,
                        cobol_value=c_tok,
                        java_value=j_tok,
                        comparison_policy=cfg.string_padding_mode,
                        expected_result=c_tok,
                        actual_result=j_tok,
                        difference=None if str_ok else "String token mismatch",
                        passed=str_ok,
                    )
                )

        # 6. Line-by-line stdout comparison when no numeric keys or when exact string padding enforced
        if not all_keys or cfg.string_padding_mode == "STRICT_FIXED_WIDTH":
            max_lines = max(len(c_cap.normalized_lines), len(j_cap.normalized_lines))
            for idx in range(max_lines):
                cl = c_cap.normalized_lines[idx] if idx < len(c_cap.normalized_lines) else "<EOF>"
                jl = j_cap.normalized_lines[idx] if idx < len(j_cap.normalized_lines) else "<EOF>"
                ok = cl == jl
                if not ok:
                    if cl.strip() == jl.strip():
                        mismatches.append("STRING_PADDING_DIFF")
                    else:
                        mismatches.append("CONTROL_FLOW_DIFF")
                comparisons.append(
                    ComparisonItem(
                        comparison_type="STDOUT_LINE",
                        field_or_channel=f"stdout_line_{idx + 1}",
                        cobol_value=cl,
                        java_value=jl,
                        comparison_policy=cfg.string_padding_mode,
                        expected_result=cl,
                        actual_result=jl,
                        difference=None if ok else f"Line {idx + 1} differs",
                        passed=ok,
                    )
                )

        # 7. Output files comparison
        all_files = sorted(set(c_cap.output_files.keys()) | set(j_cap.output_files.keys()))
        for fname in all_files:
            cf = c_cap.output_files.get(fname)
            jf = j_cap.output_files.get(fname)
            f_ok = cf == jf and cf is not None
            if not f_ok:
                mismatches.append("OUTPUT_FILE_MISMATCH")
            comparisons.append(
                ComparisonItem(
                    comparison_type="OUTPUT_FILE",
                    field_or_channel=fname,
                    cobol_value=cf,
                    java_value=jf,
                    comparison_policy="EXACT_NORMALIZED_FILE",
                    expected_result=f"{len(cf or '')} chars",
                    actual_result=f"{len(jf or '')} chars",
                    difference=None if f_ok else "File content mismatch",
                    passed=f_ok,
                )
            )

        # 8. Stderr comparison
        if cfg.compare_stderr and (c_cap.normalized_stderr or j_cap.normalized_stderr):
            err_ok = (c_cap.normalized_stderr == "") == (j_cap.normalized_stderr == "")
            if not err_ok:
                mismatches.append("STDERR_DIFF")
            comparisons.append(
                ComparisonItem(
                    comparison_type="STDERR",
                    field_or_channel="stderr",
                    cobol_value=c_cap.normalized_stderr,
                    java_value=j_cap.normalized_stderr,
                    comparison_policy="NON_EMPTY_STDERR_PARITY",
                    expected_result=c_cap.normalized_stderr or "<empty>",
                    actual_result=j_cap.normalized_stderr or "<empty>",
                    difference=None if err_ok else "Stderr presence divergence",
                    passed=err_ok,
                )
            )

        dedup_mismatches = list(dict.fromkeys(mismatches))
        all_passed = all(c.passed for c in comparisons)
        outcome: Literal["EQUIVALENT", "NOT_EQUIVALENT"] = "EQUIVALENT" if all_passed else "NOT_EQUIVALENT"
        summary = (
            f"All {len(comparisons)} semantic comparisons passed."
            if all_passed
            else f"Detected {len(dedup_mismatches)} mismatch(es): {', '.join(dedup_mismatches)}."
        )

        return TestComparisonVerdict(
            test_id=test_id,
            program_id=program_id,
            outcome=outcome,
            mismatch_categories=dedup_mismatches,
            comparisons=comparisons,
            cobol_captured=c_cap,
            java_captured=j_cap,
            summary=summary,
        )
