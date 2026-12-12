# LEGACYX — Technical Decisions & Trade-offs

This document records the core architectural and technology decisions for LEGACYX, the alternatives evaluated, and the explicit trade-offs accepted.

---

## TD-01: Hybrid Parser + Canonical IR vs. Direct LLM Code-to-Code Translation

- **Decision**: Parse COBOL into a deterministic Canonical AST and Intermediate Representation (IR) before invoking any LLM for rule extraction or Java generation.
- **Alternatives Considered**:
  1. *Prompting an LLM directly with raw `.cbl` files*: Fast to prototype, zero parser effort.
  2. *Pure deterministic rule-based transpiler (1:1 COBOL AST -> Java)*: Deterministic but produces unreadable "JOBOL" (`goto`-emulated procedural Java with global state arrays).
- **Trade-offs**:
  - **Pros**: Eliminates hallucinated variable types/scales (`PIC` layouts stay exact), enables static call/CFG analysis, isolates unsupported dialects (`EXEC CICS`) deterministically, and anchors every AI output to verifiable source spans.
  - **Cons**: Requires maintaining a COBOL preprocessor and AST/IR builder; exotic COBOL extensions not yet in the IR must be explicitly flagged rather than silently guessed.

---

## TD-02: GnuCOBOL (`cobc`) + Custom Python AST vs. Pure ANTLR4 Grammar

- **Decision**: Combine `cobc -fsyntax-only` (syntax validation & baseline compilation) with a focused, modular Python preprocessor/parser targeting the core ANSI-85/COBOL-2002 subset into Canonical IR.
- **Alternatives Considered**:
  1. *ANTLR4 / ProLeap COBOL parser (Java)*: Comprehensive grammar coverage, but adds JVM runtime coupling into the Python analysis tier and heavy parse-tree normalization overhead.
  2. *Regex-only heuristic extraction*: Fragile on nested `IF`/`EVALUATE`, `COPY REPLACING`, and multi-line statements.
- **Trade-offs**:
  - **Pros**: `cobc` provides battle-tested compiler validation and builds the exact baseline binary used in differential testing; Python AST->IR keeps the backend stack unified in Python/Pydantic and easy to test with `pytest`.
  - **Cons**: Some proprietary mainframe dialects (IBM `EXEC CICS`, `EXEC DLI`, Micro Focus extensions) are outside GnuCOBOL's native runtime and must be surfaced explicitly as `UNSUPPORTED` or `PARTIAL_STUB_REQUIRED`.

---

## TD-03: Provider-Independent LLM Gateway vs. Single-Vendor SDK

- **Decision**: Implement an internal `LLMProvider` interface supporting structured JSON-schema outputs across OpenAI, Anthropic, Google Gemini, and OpenAI-compatible local models (e.g., Ollama/vLLM).
- **Alternatives Considered**:
  1. *Hardcoding a single vendor SDK (e.g., `openai` or `google-genai` directly in business services)*.
  2. *Heavy orchestration framework lock-in (e.g., LangChain)*: Adds abstraction bloat and obscures prompt/schema debugging.
- **Trade-offs**:
  - **Pros**: Zero vendor lock-in, effortless fallback during rate limits or hackathon outages, deterministic mock provider for CI unit tests, and full visibility into prompts, tokens, and Pydantic validation retries.
  - **Cons**: Slight up-front effort to maintain thin HTTP/SDK adapters per provider.

---

## TD-04: Java 21 + `BigDecimal` Target vs. Spring Boot Heavyweight / `double` Primitives

- **Decision**: Target clean **Java 21 + Maven** (records, pattern-matching `switch`, `java.math.BigDecimal`, clean interface adapters for file/data I/O) without forcing heavy framework boilerplate unless required by the deployment adapter.
- **Alternatives Considered**:
  1. *Full Spring Boot + JPA for every migrated batch program*: Overkill for pure calculation/batch COBOL programs and slows sandbox compilation/startup.
  2. *Using `double` / `float` for COBOL `PIC 9V99`*: Causes IEEE-754 binary floating-point rounding drift (e.g., `0.1 + 0.2 != 0.3`), fatal for banking/payroll equivalence.
- **Trade-offs**:
  - **Pros**: Fast sandbox compilation, zero floating-point drift, readable modern Java 21 (`record` DTOs, `switch` expressions), and easy wrapping into a Spring Boot REST/batch service during the Deployment phase.
  - **Cons**: `BigDecimal` syntax is slightly more verbose than primitives, requiring helper utilities (`CobolDecimal`) to preserve exact COBOL truncation vs `ROUNDED` semantics.

---

## TD-05: Isolated Docker Containers vs. Host Subprocess Execution

- **Decision**: Execute all untrusted COBOL compilation/runs and generated Java compilation/runs inside ephemeral Docker containers (`--network=none`, `--read-only`, `--cap-drop=ALL`, non-root UID, `tmpfs`, strict CPU/RAM/timeout limits).
- **Alternatives Considered**:
  1. *Direct `subprocess.run()` on the backend host*: High security risk—malicious or buggy uploaded COBOL/generated Java could read `.env` API keys, access PostgreSQL, or exhaust host memory.
  2. *Full Kubernetes Pod-per-test-run*: Strongest multi-tenant isolation, but excessive operational overhead for a local/hackathon deployment.
- **Trade-offs**:
  - **Pros**: Strong process, filesystem, and network isolation with reproducible GnuCOBOL and JDK 21 toolchains across developer machines.
  - **Cons**: Requires Docker Engine on the host and incurs minor container startup overhead (mitigated by running a batch of test vectors inside a single ephemeral container invocation per job).

---

## TD-06: FastAPI + Python Backend vs. Java/Spring Backend

- **Decision**: Use **Python 3.12+ with FastAPI and Pydantic v2** for the control plane and orchestration services.
- **Alternatives Considered**:
  1. *Java/Spring Boot backend*: Aligns with the target Java language, but slower iteration for AI structured-output pipelines, text preprocessing, and differential comparison scripts.
- **Trade-offs**:
  - **Pros**: Best-in-class ecosystem for Pydantic structured LLM contracts, rapid parser/analyzer prototyping, clean async SSE streaming, and fast `pytest` suites.
  - **Cons**: Separate runtime from the Java 21 target—addressed cleanly by running Java builds inside the `legacyx-java-runner` container.

---

## TD-07: PostgreSQL (Relational + JSONB) vs. Separate Graph Database

- **Decision**: Use **PostgreSQL 16+** as the single source of truth, combining normalized relational tables (projects, files, approvals, audit ledger, test runs) with indexed `JSONB` columns for Canonical IR snapshots and AST/CFG payloads.
- **Alternatives Considered**:
  1. *PostgreSQL + Neo4j for Call/Dependency Graphs*: Rich graph traversal, but doubles infrastructure footprint and transactional consistency complexity.
- **Trade-offs**:
  - **Pros**: ACID transactions across approvals and audit events, single container dependency, easy backups, and sufficient graph querying via recursive CTEs or in-memory NetworkX over loaded IR snapshots.
  - **Cons**: Deep multi-hop cross-repository graph queries at 100k+ file scale would eventually benefit from a dedicated graph index, which can be added later as a read replica.

---

## TD-08: Explicit Human Approval Gates vs. Fully Autonomous Self-Healing

- **Decision**: Require explicit human sign-off before accepting a `MigrationPlan`, committing generated code, applying an AI `CorrectionProposal`, or exporting deployment artifacts.
- **Alternatives Considered**:
  1. *Zero-touch auto-apply loop until tests pass*: Appealing for demos, but risks "reward hacking" (an AI modifying tests or relaxing assertions to pass equivalence) or introducing subtle semantic changes unnoticed.
- **Trade-offs**:
  - **Pros**: Enterprise auditability, prevents silent test tampering, keeps the human architect accountable for business-rule interpretations.
  - **Cons**: Adds interactive clicks to the workflow (streamlined in UI with clear diff previews and one-click "Approve & Re-Verify" actions).
