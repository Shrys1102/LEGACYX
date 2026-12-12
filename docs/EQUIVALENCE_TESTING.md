# LEGACYX — Functional Equivalence Testing Strategy

Proving functional equivalence between legacy COBOL and modernized Java 21 is the cornerstone of LEGACYX. Syntax compilation alone proves nothing about business-logic correctness. LEGACYX uses **Differential Execution (Golden Master Oracle)** inside isolated containers, backed by precision-aware output normalization and explicit coverage thresholds.

> **Core Policy**: LEGACYX **never** claims "100% Functional Equivalence" unconditionally. Reports explicitly state the exact test suite size, rule/branch/line coverage achieved, any untested paths, and any unresolved discrepancies.

---

## 1. Differential Testing Architecture

For every migratable COBOL program (or entry-point unit), LEGACYX runs the **exact same canonical test vectors** against two independent binaries:

1. **Legacy Baseline (`legacyx-cobol-runner`)**:
   - Compiled via `cobc -x` (GnuCOBOL) from the verified original source + copybooks.
   - Executed via a deterministic harness that feeds `stdin`, CLI arguments, or fixed-format input record files and captures `stdout`, `stderr`, exit code, and output files.
2. **Modernized Target (`legacyx-java-runner`)**:
   - Compiled via `mvn test-compile` (Java 21).
   - Executed via a thin differential runner harness invoking the generated Java service/entry point with the identical deserialized inputs and capturing `stdout`, `stderr`, exit code, and output records.

Both executions occur inside `--network=none`, `--read-only`, resource-capped Docker containers.

---

## 2. Automated Input Generation Strategy

Relying on 2–3 happy-path examples misses subtle COBOL edge cases. The **Test Generation Service** synthesizes multi-layered test suites from the Canonical IR and extracted Business Rules:

### 2.1 Domain & `PIC`-Clause Boundary Synthesis (Deterministic)
For every input field in `LINKAGE`, `FILE SECTION`, or input `WORKING-STORAGE`:
- **Unsigned Numeric (`PIC 9(n)V9(m)`)**: `0`, smallest positive quantum (`0.01`), max representable value (`999...99`), and overflow boundary (to verify `ON SIZE ERROR` / truncation).
- **Signed Numeric (`PIC S9(n)V9(m)`)**: negative max, `-0.01`, `0.00`, `+0.01`, positive max.
- **Alphanumeric (`PIC X(n)`)**: empty/all-spaces, exact length `n`, length `> n` (truncation check), leading/trailing spaces, special characters.
- **`88`-Level Condition Values**: every enumerated `VALUE` plus at least one out-of-range invalid value.
- **`OCCURS` Tables**: empty/min count (`1`), mid index, max index `N`.

### 2.2 Business-Rule & Branch-Targeted Synthesis (Hybrid Deterministic + AI)
- For each extracted `BusinessRule` (`condition_expr`), the Test Generator produces paired **Boundary-On / Boundary-Off** test vectors (e.g., for `WS-HOURS-WORKED > 40.00`, generates `39.99`, `40.00`, and `40.01`).
- For `EVALUATE` / `IF-ELSE` chains, generates one vector per branch arm plus the `WHEN OTHER` fallback.

### 2.3 File & Batch Edge Cases
- Empty input file (0 records -> immediate `AT END` path).
- Single-record file.
- Multi-record batch file exercising accumulator resets and control breaks.

### 2.4 Dual Output Emission
Each generated test case `TC-xxx` is persisted as:
- A canonical JSON vector (fed to the COBOL harness + Java differential runner).
- A standalone **JUnit 5** test method (`@Test` / `@ParameterizedTest`) inside the generated Maven project so the modernized codebase retains permanent regression tests.

---

## 3. Output Normalization Rules

Raw byte-for-byte `diff` produces false failures on benign representation differences (e.g., line endings or fixed-width padding). LEGACYX applies **typed, auditable normalization profiles**:

| Output Channel / Type | Normalization Policy | Strictness Mode |
| :--- | :--- | :--- |
| **Line Endings** | Normalize `\r\n` -> `\n` | Always applied |
| **Exit Codes** | Exact integer equality (`cobol_rc == java_rc`) | Strict |
| **`PIC X(n)` Strings** | Configurable: `STRICT_FIXED_WIDTH` (exact trailing spaces preserved) for record files; `TRIM_TRAILING_SPACES` optional for human-readable report stdout | Explicit per field/channel |
| **Numeric Display (`PIC 9` / `S9`)** | Normalize leading zeros (`00042.50` == `42.50`) and explicit sign placement (`-42.50` vs `42.50-` or trailing overpunch `42.5}`) via canonical `Decimal` parser | Strict numeric value & scale |
| **Output Record Files** | Parsed record-by-record using the IR `FD` record layout when structured; line-by-line normalized text otherwise | Field-level comparison |
| **Non-Deterministic Metadata** | User-configured ignore masks for `CURRENT-DATE` / `ACCEPT TIME` timestamps (injected deterministically via clock abstraction whenever possible) | Masked only if declared |

---

## 4. Decimal Precision & Rounding Handling

COBOL financial and batch workloads depend on **exact base-10 fixed-point arithmetic**. Floating-point drift is unacceptable.

### Key Semantics Preserved & Verified
1. **Scale Preservation**: `PIC S9(7)V99` maps to `BigDecimal` with scale `2`.
2. **COBOL Truncation vs. `ROUNDED`**:
   - In COBOL, `COMPUTE A = B * C` (without `ROUNDED`) **truncates** excess fractional digits toward zero (`RoundingMode.DOWN`).
   - With `ROUNDED`, COBOL rounds half away from zero (`RoundingMode.HALF_UP` for positive/negative magnitudes).
   - Java `BigDecimal` comparisons verify **exact scale and value (`compareTo == 0` AND `scale() == expectedScale`)**—no epsilon tolerance (`±0.01`) is permitted on financial fields unless explicitly configured as an intentional tolerance policy.
3. **Intermediate Precision & Overflow (`ON SIZE ERROR`)**:
   - Integer/decimal truncation when storing a larger intermediate result into a smaller `PIC` receiver without `ON SIZE ERROR` is modeled explicitly by `CobolDecimal.assign(value, precision, scale, rounded)` and verified by overflow test vectors.

---

## 5. Coverage Metrics & Equivalence Criteria

An equivalence run computes three distinct coverage dimensions before reporting status:

1. **Java Coverage (JaCoCo)**:
   - Line coverage and branch coverage measured during JUnit / differential execution inside `legacyx-java-runner`.
2. **COBOL Coverage (Instrumentation / Paragraph Trace)**:
   - Paragraph/branch execution trace (via GnuCOBOL trace/coverage instrumentation or `DISPLAY` trace markers in the sandbox copy) verifying which COBOL paragraphs were actually exercised by the test suite.
3. **Business Rule Coverage**:
   - Percentage of extracted `BusinessRule` items that have at least one passing positive and negative (boundary) differential test case.

### Equivalence Verdict Classification

| Verdict | Condition |
| :--- | :--- |
| **`VERIFIED_EQUIVALENT`** | `failed == 0`, `total_cases > 0`, `business_rule_coverage == 100%`, and Java/COBOL branch coverage meets configured threshold (e.g., `>= 85%`) |
| **`PASSED_WITH_COVERAGE_GAPS`** | `failed == 0`, but uncovered COBOL paragraphs or rules remain (reported explicitly—never labeled fully equivalent) |
| **`FAILED_EQUIVALENCE`** | One or more differential mismatches (`DECIMAL_ROUNDING_MISMATCH`, `STRING_PADDING_DIFF`, `CONTROL_FLOW_DIFF`, `EXIT_CODE_MISMATCH`, `RUNTIME_EXCEPTION`, `TIMEOUT`) |

---

## 6. Failure Reporting & Correction Loop Integration

When a mismatch occurs, the Equivalence Engine produces a structured `EquivalenceFailureReport`:

- **Minimal Failing Input Vector** (`TC-019` JSON payload).
- **Structured Diff**: Field-level or line-level `expected (COBOL)` vs `actual (Java)` with exact byte/decimal representation.
- **Failure Classification**: Categorized automatically (`DECIMAL_ROUNDING_MISMATCH`, `OFF_BY_ONE_INDEX`, `NULL_VS_SPACES`, `TRUNCATION_DIFF`, `BRANCH_CONDITION_INVERSION`).
- **Bidirectional Traceability Links**: Points directly to the suspected `BusinessRule`, COBOL `source_span` (`file:line`), and Java `source_span` (`file:line`).
- **Controlled AI Correction Trigger**: The failure report is passed to the AI Correction Agent to synthesize a `CorrectionProposal` (root-cause explanation + unified diff). The patch **cannot be applied or deployed** until an architect reviews the diff and submits an explicit `APPROVED` decision, after which the full differential suite re-runs cleanly.
