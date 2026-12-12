# LEGACYX — System Architecture

## 1. Architectural Vision & Design Philosophy

LEGACYX is designed around a **Hybrid Deterministic + AI Architecture**. Legacy modernization fails when LLMs act as unverified translators; conversely, pure rule-based transpilers produce unidiomatic, brittle Java code that collapses on business-logic abstractions.

LEGACYX resolves this tension by separating responsibilities across three strict tiers:

1. **Deterministic Structural Tier (Parsers & Static Analyzers)**: Extracts exact syntax, `DATA DIVISION` memory layouts (`PIC`, `USAGE`, `OCCURS`, `REDEFINES`), paragraph control-flow graphs (CFG), call graphs, and copybook dependencies. Unsupported constructs are flagged deterministically *before* migration.
2. **Constrained AI Cognitive Tier (Orchestrated Agents)**: Interprets semantic intent, extracts human-readable business rules, plans idiomatic Java 21 module boundaries, emits Java code and JUnit tests against strict JSON/Pydantic contracts, and proposes targeted corrections when tests fail.
3. **Deterministic Verification & Sandbox Tier (Compilers & Differential Oracles)**: Compiles both legacy COBOL (via GnuCOBOL) and generated Java 21 (via Maven) inside isolated Docker containers, executes identical test suites against both, normalizes outputs with fixed-point decimal awareness, and records cryptographically verifiable audit trails.

**Non-Negotiable Invariants**:
- LLM outputs are treated as **untrusted data proposals**, never directly executed.
- Every generated Java artifact must pass deterministic syntax/type checks and compilation (`javac`/`mvn`) before execution.
- All uploaded legacy sources and generated binaries execute inside **unprivileged, network-disabled containers** with strict CPU, RAM, disk, and wall-clock caps.
- No AI-proposed migration or patch is committed without **explicit human approval**.
- Functional equivalence is **never claimed** without passing differential test evidence covering defined rule/branch criteria; gaps and untested paths are reported explicitly.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    User["User / Migration Architect"] --> FE["Frontend (React + TS + Vite + Tailwind)"]
    FE <-->|"REST + SSE/WS"| API["API Gateway & Auth/Approval Layer (FastAPI)"]

    subgraph Core["Backend Modular Services (Python + Pydantic)"]
        ING["1. Legacy Ingestion"]
        PARSE["2. COBOL Parser & Preprocessor"]
        STATIC["3. Static Analysis & IR Builder"]
        RULES["4. Business Rule Extractor"]
        AI["5. AI Agent Orchestrator (Provider-Independent)"]
        CODEGEN["6. Java 21 Code Generator"]
        DEPMOD["7. Dependency Modernizer"]
        TESTGEN["8. Automated Test Generator"]
        EQUIV["9. Equivalence Verification Engine"]
        DEPLOY["10. Build & Deployment Automator"]
        AUDIT["11. Audit & Bidirectional Traceability"]
    end

    API --> ING
    API --> AUDIT
    API --> DEPLOY
    ING --> PARSE --> STATIC --> RULES
    STATIC --> CODEGEN
    RULES --> AI
    AI <--> CODEGEN
    AI <--> DEPMOD
    STATIC --> TESTGEN
    RULES --> TESTGEN

    subgraph Sandbox["Isolated Execution Plane (Docker)"]
        COBOL_BOX["GnuCOBOL Sandbox Runner (cobc + binary)"]
        JAVA_BOX["Java 21 + Maven Sandbox Runner"]
    end

    CODEGEN -->|"Validated Source"| JAVA_BOX
    DEPMOD --> JAVA_BOX
    PARSE -->|"Normalized COBOL"| COBOL_BOX
    TESTGEN -->|"Test Vectors"| COBOL_BOX
    TESTGEN -->|"JUnit + Vectors"| JAVA_BOX

    COBOL_BOX -->|"Baseline Outputs"| EQUIV
    JAVA_BOX -->|"Migrated Outputs"| EQUIV
    EQUIV -->|"Diffs & Diagnostics"| AI
    AI -->|"Proposed Patch (Requires Human Approval)"| API

    Core <--> DB[("PostgreSQL (State, IR, Audit Ledger)")]
    Core <--> ART[("Artifact Store (Sources, IR, Jars, Reports)")]
```

---

## 3. Component Responsibilities

Each component is implemented as an isolated Python package under `backend/app/modules/` (or `frontend/` / `sandbox/`) with explicit Pydantic input/output contracts so each can be unit-tested independently.

### 3.1 Frontend (`frontend/`)
- **Stack**: React, TypeScript, Vite, Tailwind CSS.
- **Responsibilities**:
  - Project onboarding (ZIP upload, Git URL intake, file inventory & supportability matrix).
  - Visual explorer for Copybook dependency graphs, Program Call Graphs, and IR trees.
  - Business Rule catalog with interactive source-line highlighting (`COBOL <-> Rule`).
  - Side-by-side COBOL-vs-Java diff & traceability viewer.
  - Differential Equivalence dashboard (pass/fail matrix, decimal precision diffs, coverage bars).
  - Explicit **Human Approval Gate** UI for migration plans, generated Java files, and AI correction patches.
  - Exportable Bidirectional Traceability & Audit Report viewer.

### 3.2 API Layer (`backend/app/api/`)
- **Stack**: FastAPI, Pydantic v2, SSE / WebSockets.
- **Responsibilities**:
  - Request validation, rate limiting, RFC 7807 structured error responses.
  - Orchestrating asynchronous pipeline jobs (ingestion, parsing, migration, differential runs) and streaming live progress events to the UI.
  - Enforcing approval-state transitions (`PENDING_APPROVAL -> APPROVED | REJECTED`) before any generated code or AI patch advances to deployment or overwrites active targets.

### 3.3 Legacy Ingestion (`backend/app/modules/ingestion/`)
- **Responsibilities**:
  - Safe extraction of uploaded ZIP archives (zip-slip path traversal protection, decompression bomb/size limits, file count caps) or shallow Git clones.
  - Encoding detection and normalization (UTF-8, ISO-8859-1, optional EBCDIC-to-ASCII transcoding for text sources).
  - File classification (`.cbl`/`.cob` programs, `.cpy` copybooks, `.jcl` batch scripts, data fixtures, unknown binaries).
  - Computing immutable `SHA-256` content digests for every ingested artifact.

### 3.4 Parsing (`backend/app/modules/parsing/`)
- **Responsibilities**:
  - COBOL source format normalization (fixed 80-column format sequence/indicator/area-A/B stripping vs free-format).
  - Deterministic `COPY ... REPLACING ...` copybook resolution and expansion with source-origin maps (`expanded_line -> original_file:line`).
  - Syntax validation via `cobc -fsyntax-only` (in an isolated process/container) paired with a deterministic Python AST builder.
  - Explicit flagging of unsupported dialects/constructs (`EXEC CICS`, `EXEC DLI`, `ALTER`, etc.) via `UnsupportedConstructDiagnostic`.

### 3.5 Static Analysis & IR (`backend/app/modules/static_analysis/` & `ir/`)
- **Responsibilities**:
  - Building the **Canonical Intermediate Representation (IR)**—a language-neutral, schema-validated JSON/Pydantic model of divisions, typed variables (`PIC`, scale, signedness, `OCCURS`, `REDEFINES`), paragraphs, control-flow edges, and I/O descriptors.
  - Generating inter-program call graphs (`CALL`), paragraph perform-graphs (`PERFORM`), and variable read/write/mutate dependency sets.
  - Calculating complexity metrics (cyclomatic complexity, copybook fan-in, supportability tier: `AUTO_MIGRATABLE`, `PARTIAL_STUB_REQUIRED`, `UNSUPPORTED`).

### 3.6 Business Rule Extraction (`backend/app/modules/rules/`)
- **Responsibilities**:
  - Deterministic extraction of conditional branches (`IF`, `EVALUATE`, `88`-level condition names) and arithmetic/state-mutation blocks from the IR.
  - AI-assisted semantic enrichment translating low-level COBOL flags and paragraph names into structured Business Rules (`rule_id`, `title`, `natural_language_statement`, `preconditions`, `formula_or_action`, `input_fields`, `output_fields`, `source_spans`, `confidence`).
  - Persisting rules in PostgreSQL for human review and test-case linkage.

### 3.7 AI Orchestration (`backend/app/modules/ai_orchestration/`)
- **Responsibilities**:
  - Provider-independent LLM Gateway (`LLMProvider` interface supporting OpenAI, Anthropic, Google Gemini, or OpenAI-compatible local endpoints via environment configuration).
  - Versioned prompt templates grounded strictly in the Canonical IR and source spans (never raw unparsed dumps alone).
  - Strict **Structured Output Enforcement** using Pydantic JSON schemas; invalid JSON or schema violations trigger bounded deterministic retries.
  - Coordinating specialized logical agents:
    1. *Semantic Rule Interpreter Agent*
    2. *Migration Planner Agent* (maps COBOL programs/copybooks to Java packages/classes/DTOs)
    3. *Java Code Synthesis Agent*
    4. *Test Vector & JUnit Synthesis Agent*
    5. *Equivalence Diagnostic & Correction Agent*

### 3.8 Code Generation (`backend/app/modules/codegen/`)
- **Responsibilities**:
  - Transforming approved migration plans + IR + AI-synthesized method bodies into clean Java 21 source files.
  - Enforcing deterministic guardrails before any file leaves the generator:
    - Fixed-point arithmetic enforcement (`java.math.BigDecimal` for scaled `PIC` fields—blocking accidental `float`/`double` usage).
    - Forbidden API/import AST/regex check (blocking `Runtime.exec`, `ProcessBuilder`, raw socket calls, filesystem escapes).
    - `javac` / Maven compilation verification inside the sandbox.
  - Recording line-level provenance headers/metadata mapping each Java method back to IR node IDs and COBOL source lines.

### 3.9 Dependency Modernization (`backend/app/modules/dependency_modernization/`)
- **Responsibilities**:
  - Converting COBOL `COPYBOOK` structures into immutable Java 21 `record` types or typed DTOs with validation annotations.
  - Mapping `SELECT ... ASSIGN TO` sequential/indexed file I/O into clean Java interfaces (`RecordReader<T>`, `RecordWriter<T>`, repository adapters) with reference local-file adapters for differential testing.
  - Generating standard Maven `pom.xml` manifests (Java 21, JUnit 5, AssertJ, Jackson/SLF4J, JaCoCo).

### 3.10 Automated Test Generation (`backend/app/modules/test_generation/`)
- **Responsibilities**:
  - Generating deterministic test input suites from `PIC` field bounds (min, max, zero, negative, max precision decimals, string truncation boundaries) and extracted business rules.
  - Generating JUnit 5 test classes exercising the Java 21 target alongside canonical JSON input fixtures fed to the COBOL harness.

### 3.11 Equivalence Verification (`backend/app/modules/equivalence/`)
- **Responsibilities**:
  - Orchestrating parallel or sequential execution of identical test vectors on:
    - **Baseline Runner**: Compiled GnuCOBOL binary in Docker.
    - **Target Runner**: Compiled Java 21 Maven artifact in Docker.
  - Normalizing stdout, stderr, exit codes, and output record files.
  - Performing precision-aware comparison (`BigDecimal` scale/rounding comparison, trailing-space rules for `PIC X`).
  - Computing functional equivalence score, rule coverage, and structured discrepancy reports that trigger the AI correction workflow upon failure.

### 3.12 Build & Deployment (`backend/app/modules/deployment/`)
- **Responsibilities**:
  - Running `mvn test package` in a clean build container.
  - Generating a production-ready multi-stage `Dockerfile` for the modernized Java 21 service.
  - Producing downloadable ZIP bundles or committing approved artifacts to a target Git branch (only after human approval and equivalence gate checks).

### 3.13 Audit & Traceability (`backend/app/modules/audit/`)
- **Responsibilities**:
  - Maintaining an append-only transformation ledger (`audit_events`) recording every ingestion hash, IR version, LLM prompt/model/version (without leaking secrets), human approval decision, compilation result, and differential test run.
  - Generating the **Bidirectional Traceability Matrix** and exportable Audit Reports (JSON + Markdown/PDF-ready HTML).

---

## 4. End-to-End Data Flow

```mermaid
sequenceDiagram
    actor Architect
    participant API as FastAPI Backend
    participant Det as Ingestion / Parser / IR
    participant AI as AI Orchestrator
    participant Val as Deterministic Validator
    participant Box as Docker Sandboxes (COBOL & Java)
    participant Eq as Equivalence Engine
    participant Audit as Audit Ledger

    Architect->>API: 1. Upload COBOL ZIP / Git URL
    API->>Det: 2. Ingest, normalize, expand copybooks, build Canonical IR
    Det->>Audit: Record file hashes, AST/IR, unsupported flags
    Det-->>Architect: 3. Display Supportability & Call Graph

    API->>AI: 4. Extract Business Rules from IR + Source Spans
    AI-->>Architect: Present Rules for Review/Edit
    Architect->>API: 5. Approve Migration Plan

    API->>AI: 6. Synthesize Java 21 Classes & Dependency Adapters
    AI->>Val: 7. Validate schemas, ban unsafe APIs, check BigDecimal rules
    Val->>Box: 8. Compile Java (mvn compile) & COBOL (cobc -x)
    Val-->>Architect: Present Generated Java + Compile Status

    API->>Box: 9. Run Differential Test Vectors (COBOL vs Java)
    Box->>Eq: 10. Collect stdout, exit codes, output records
    Eq->>Audit: Record Equivalence Results & Coverage

    alt Mismatch Detected
        Eq->>AI: 11. Diagnose diff + source spans -> Propose Patch
        AI-->>Architect: 12. Request Explicit Human Approval for Patch
        Architect->>API: Approve Patch -> Re-run Sandbox & Equivalence
    end

    Architect->>API: 13. Approve Final Modernization & Export Build/Audit Report
    API->>Audit: Seal Bidirectional Traceability Report
```

---

## 5. AI Agent Architecture

LEGACYX uses a **Bounded Multi-Agent Pipeline** coordinated by deterministic Python state machines—never an open-ended autonomous agent with unrestricted shell access.

| Agent | Input Context | Output Contract (Pydantic) | Deterministic Gate |
| :--- | :--- | :--- | :--- |
| **Rule Extractor** | IR Paragraph + Variable Map + Source Snippet | `BusinessRuleExtractionResponse` | Verifies every `source_span` exists in AST and referenced variables exist in `DATA DIVISION` |
| **Migration Planner** | Program IR + Copybook Graph + Call Graph | `MigrationPlan` (packages, classes, DTOs, adapters) | Verifies 100% of supported paragraphs and copybooks are mapped with no orphan symbols |
| **Java Synthesizer** | Approved `MigrationPlan` + Single Program/Paragraph IR | `GeneratedJavaArtifact` (code + line provenance map) | Forbidden-import scanner, `BigDecimal` numeric check, `javac`/Maven compile |
| **Test Synthesizer** | `PIC` constraints + `BusinessRule` list | `TestSuiteSpec` (JSON vectors + JUnit 5) | Schema validation + range check against `PIC` definitions + JUnit compile |
| **Correction Agent** | Compiler error or Equivalence Diff + COBOL/Java spans | `CorrectionProposal` (unified diff + root cause) | Patch must target only failing artifact, pass static validator, and await **Human Approval** |

**Key AI Safeguards**:
- **Provider Abstraction**: `LLMProvider` protocol decouples prompts and Pydantic structured-output parsing from OpenAI, Anthropic, Gemini, or local vLLM/Ollama endpoints.
- **No Direct Execution**: Agents output structured JSON objects only. A deterministic code assembly & validation layer writes validated artifacts to isolated workspace directories.
- **Prompt Provenance**: Model ID, prompt template version, token usage, and validation outcome are logged in `audit_events` for every AI call.

---

## 6. Execution Architecture (Isolated Sandboxes)

Both legacy COBOL execution and generated Java execution run untrusted code and must be completely isolated from the host and backend database.

### Container Specifications

| Property | `legacyx-cobol-runner` | `legacyx-java-runner` |
| :--- | :--- | :--- |
| **Base Image** | Minimal Debian/Alpine + GnuCOBOL (`cobc`) | Eclipse Temurin JDK 21 (JRE/JDK slim) + Maven |
| **Network** | `--network=none` (completely disabled) | `--network=none` (offline Maven `.m2` cache mounted read-only) |
| **User** | Non-root UID `10001` | Non-root UID `10001` |
| **Root Filesystem** | `--read-only` | `--read-only` |
| **Writable Mounts** | Ephemeral `/work/out` (`tmpfs`, size-capped 64 MB) | Ephemeral `/work/target` (`tmpfs`, size-capped 128 MB) |
| **Input Mounts** | `/work/src` & `/work/in` mounted `:ro` | `/work/src` & `/work/in` mounted `:ro` |
| **Resource Limits** | `1 vCPU`, `256 MB RAM`, `--pids-limit=64`, `10s` per test timeout | `1 vCPU`, `512 MB RAM`, `--pids-limit=128`, `15s` per test timeout |
| **Linux Capabilities** | `--cap-drop=ALL`, `--security-opt=no-new-privileges` | `--cap-drop=ALL`, `--security-opt=no-new-privileges` |

---

## 7. Security Boundaries & Trust Zones

1. **Trust Zone A — Browser / Client**: Untrusted input boundary; all payloads validated by Pydantic schemas in FastAPI.
2. **Trust Zone B — Control Plane (FastAPI + PostgreSQL)**: Holds LLM API keys (via environment variables only), manages project state and audit logs, **never executes uploaded COBOL or generated Java directly in-process**.
3. **Trust Zone C — Untrusted Ingestion Staging**: Archive extraction enforces path canonicalization (blocking `../` zip-slip), maximum uncompressed size (e.g., 50 MB), maximum file count, and rejects unexpected executable binaries.
4. **Trust Zone D — AI Provider Boundary**: Outbound prompts pass through an optional PII/secret redactor before leaving the control plane; no database credentials or host secrets are ever included in prompts.
5. **Trust Zone E — Ephemeral Execution Sandboxes**: Zero network, zero host filesystem access, dropped capabilities, strict timeouts to mitigate infinite COBOL `PERFORM UNTIL` loops or malicious Java code.
6. **Human-in-the-Loop Gate**: State transitions for `Approve Migration Plan`, `Approve Generated Code`, `Approve AI Correction Patch`, and `Trigger Deployment Export` require explicit user confirmation recorded with timestamp and actor in the audit ledger.
