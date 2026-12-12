# LEGACYX — Containerized Differential Verification Architecture

This document defines how LEGACYX compiles and executes untrusted legacy COBOL and generated Java 21 programs inside isolated Docker sandboxes, captures normalized observable behavior, and links verified failures into M6 self-healing.

---

## 1. Security Isolation Boundaries

Every container invocation in `CompilationService`, `CobolExecutionAdapter`, and `JavaExecutionAdapter` enforces defense-in-depth flags:

| Flag | Purpose |
| :--- | :--- |
| `--rm` | Destroy ephemeral container immediately after exit |
| `-i` | Controlled standard input injection without pseudo-TTY allocation |
| `--network=none` | Complete network egress/ingress isolation |
| `--read-only` | Immutable container root filesystem |
| `--cap-drop=ALL` | Drop all Linux kernel capabilities |
| `--security-opt=no-new-privileges` | Prevent setuid/setgid privilege escalation |
| `--pids-limit=64` (128 for Maven) | Fork-bomb mitigation |
| `--memory=512m --cpus=1` | Deterministic CPU/memory starvation prevention |
| `--user 10001:10001` | Unprivileged non-root `sandbox` execution |
| `-v <staged_src>:/work/src:ro` | Immutable read-only source bind |
| `--tmpfs /work/target:rw,nosuid,nodev,size=128m` | Ephemeral writable build/execution workspace (`TMPDIR=/work/target/tmp`) |

Untrusted code is **never** executed on the backend host. Docker socket access is confined to backend adapters and never exposed to application users.

---

## 2. Container Images & Pinned Toolchains

### 2.1 `legacyx-cobol-runner` ([cobol-runner.Dockerfile](../docker/cobol-runner.Dockerfile))
- **Base OS**: `debian:bookworm-20250203-slim`
- **Packages**: `gnucobol`, `gcc`, `libc6-dev`
- **Writable Temp Strategy**: `TMPDIR=/work/target/tmp` avoids `--read-only` failures when `cobc`/`gcc` create temporary C/object artifacts under `/tmp`.
- **Execution Command**:
  1. Stages immutable source + test-vector harness in temporary host dir mounted `:ro` (COBOL originals remain untouched).
  2. Copies to `/work/target/build`, compiles with `cobc -x [-free] [-I <copybook_dir>] -o /work/target/prog`.
  3. Emits compile banner delimiter `===LEGACYX_COMPILE_END===` and executes `/work/target/prog` cleanly.

### 2.2 `legacyx-java-runner` ([java-runner.Dockerfile](../docker/java-runner.Dockerfile))
- **Base Image**: `maven:3.9.9-eclipse-temurin-21-alpine` (Eclipse Temurin JDK 21 + Apache Maven 3.9.9)
- **Offline Maven Repository (`/opt/m2-repo`)**: Pre-warmed at image build time using matching POM compiler (`3.13.0`), surefire (`3.5.2`), and `junit-jupiter:5.11.4` artifacts so `mvn -B -o -Dmaven.repo.local=/opt/m2-repo` works cleanly under `--network=none --read-only`.
- **Execution Command**:
  1. Stages read-only copy of generated Maven project plus ephemeral `LegacyxDiffDriver.java` (initializes `*State` fields identically via `CobolDecimal`/`CobolString`).
  2. Compiles (`mvn -B -o compile`), prints `===LEGACYX_COMPILE_END===`, and invokes `java -cp target/classes <pkg>.LegacyxDiffDriver`.

---

## 3. Input Equivalence, Output Normalization & Base-10 Comparison

1. **`InputNormalizationService`**: Formats canonical test vector inputs identically across COBOL fixed-width/scale boundaries (`PIC 9/S9/V9`, `PIC X(n)`), strips signs on unsigned fields matching COBOL storage, normalizes CRLF -> LF, and logs all input conversions.
2. **`OutputCaptureService`**: Preserves raw `stdout` and `stderr` alongside configured normalization (`normalize_line_endings`, `EXACT_SCALE` vs `CANONICAL_DECIMAL_VALUE`, `STRICT_FIXED_WIDTH` vs `TRIM_TRAILING_SPACES`, explicit timestamp masks).
3. **`SemanticComparisonEngine`**:
   - Compares numbers with `decimal.Decimal` (`parse_cobol_decimal_token` handles leading zeros like `00150` / `0001250.50` and trailing minus signs like `42.50-`).
   - Strictly enforces: `TOOLING_UNAVAILABLE` and `COMPILATION_FAILED` always produce `INCONCLUSIVE` — never misclassified as business logic pass or fail.

---

## 4. M5 -> M6 Real Verification Feedback Loop

```
M5 ComparisonResult (NOT_EQUIVALENT)
  └─> FailureAnalysisEngine (COBOL span + Java span + IR node + BusinessRule)
        └─> RootCauseAgent (Pydantic-validated hypothesis / risk)
              └─> SafePatchService (unified diff, SHA-256 lock, path containment)
                    └─> Human Approval Gate (APPROVED required)
                          └─> apply_patch_to_new_version -> v<N+1> (immutable v<N> kept)
                                └─> Isolated M5 Regression Run -> REGRESSION_PASSED (only if executed > 0 & failed == 0)
```
