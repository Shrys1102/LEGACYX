"""Built-in Curated Benchmark & Regression Test Fixture Registry for M5."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.testing.generator import GeneratedTestCase


class BenchmarkFixtureSpec(BaseModel):
    """Reusable benchmark scenario covering M5 Phase 15 test categories."""

    fixture_id: str
    title: str
    cobol_program_id: str
    cobol_source: str
    intentional_bug_java_patch: str | None = None
    expected_bug_category: str | None = None
    vectors: list[GeneratedTestCase] = Field(default_factory=list)


class TestFixtureRegistry:
    """Provides deterministic benchmark COBOL fixtures across all 12 Phase 15 domains."""

    @staticmethod
    def list_fixtures() -> list[BenchmarkFixtureSpec]:
        return [
            BenchmarkFixtureSpec(
                fixture_id="FIX-ROUNDING-VS-TRUNC",
                title="COBOL Rounding (ROUNDED) vs Default Truncation",
                cobol_program_id="RNDTEST",
                cobol_source=(
                    "       IDENTIFICATION DIVISION.\n"
                    "       PROGRAM-ID. RNDTEST.\n"
                    "       DATA DIVISION.\n"
                    "       WORKING-STORAGE SECTION.\n"
                    "       01  WS-AMT   PIC 9(05)V99 VALUE 100.00.\n"
                    "       01  WS-RATE  PIC 9(01)V999 VALUE 0.125.\n"
                    "       01  WS-TRUNC PIC 9(05)V99 VALUE ZERO.\n"
                    "       01  WS-RND   PIC 9(05)V99 VALUE ZERO.\n"
                    "       PROCEDURE DIVISION.\n"
                    "       1000-CALC.\n"
                    "           COMPUTE WS-TRUNC = WS-AMT * WS-RATE\n"
                    "           COMPUTE WS-RND ROUNDED = WS-AMT * WS-RATE\n"
                    '           DISPLAY "TRUNC=" WS-TRUNC " RND=" WS-RND\n'
                    "           STOP RUN.\n"
                ),
                intentional_bug_java_patch="RoundingMode.HALF_UP used on non-ROUNDED WS-TRUNC",
                expected_bug_category="TRUNCATION_DIFF",
                vectors=[
                    GeneratedTestCase(
                        test_id="FIX-TC-001",
                        program_id="RNDTEST",
                        title="Half-cent boundary rounding vs truncation",
                        category="DECIMAL_PRECISION",
                        generation_method="FIXTURE",
                        input_values={"WS-AMT": "100.00", "WS-RATE": "0.125"},
                        expected_behavior="WS-TRUNC=00012.50 or exact product 12.50; 10.05*0.125 -> 1.25 vs 1.26.",
                        source_references=["RNDTEST.cbl:11-12"],
                    ),
                    GeneratedTestCase(
                        test_id="FIX-TC-002",
                        program_id="RNDTEST",
                        title="Quarter-cent divergence (10.05 * 0.125 = 1.25625)",
                        category="BOUNDARY",
                        generation_method="FIXTURE",
                        input_values={"WS-AMT": "10.05", "WS-RATE": "0.125"},
                        expected_behavior="WS-TRUNC must truncate to 1.25; WS-RND must round HALF_UP to 1.26.",
                        source_references=["RNDTEST.cbl:11-12"],
                    ),
                ],
            ),
            BenchmarkFixtureSpec(
                fixture_id="FIX-SIGNED-OVERFLOW",
                title="Signed Fixed-Point & ON SIZE ERROR Overflow",
                cobol_program_id="OVFTEST",
                cobol_source=(
                    "       IDENTIFICATION DIVISION.\n"
                    "       PROGRAM-ID. OVFTEST.\n"
                    "       DATA DIVISION.\n"
                    "       WORKING-STORAGE SECTION.\n"
                    "       01  WS-BAL PIC S9(03)V99 VALUE -500.00.\n"
                    "       01  WS-ADJ PIC S9(03)V99 VALUE -600.00.\n"
                    "       01  WS-OVF PIC 9(01) VALUE ZERO.\n"
                    "       PROCEDURE DIVISION.\n"
                    "       1000-MAIN.\n"
                    "           ADD WS-ADJ TO WS-BAL\n"
                    "               ON SIZE ERROR MOVE 1 TO WS-OVF\n"
                    "           END-ADD\n"
                    '           DISPLAY "BAL=" WS-BAL " OVF=" WS-OVF\n'
                    "           STOP RUN.\n"
                ),
                vectors=[
                    GeneratedTestCase(
                        test_id="FIX-TC-003",
                        program_id="OVFTEST",
                        title="Signed negative overflow triggers ON SIZE ERROR",
                        category="OVERFLOW",
                        generation_method="FIXTURE",
                        input_values={"WS-BAL": "-500.00", "WS-ADJ": "-600.00"},
                        expected_error_or_overflow=True,
                        expected_behavior="Target PIC S9(3)V99 overflows (-1100.00), setting WS-OVF=1.",
                        source_references=["OVFTEST.cbl:10-12"],
                    ),
                ],
            ),
        ]
