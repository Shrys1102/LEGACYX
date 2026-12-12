# LEGACYX — Selection & Live Demo Readiness Report

**Audit Date**: 2026-12-04  
**Event**: *CODERED'26 × Unisys* — PS 01: AI-Driven Legacy Application Modernization  
**Institution**: BMS Institute of Technology and Management

---

## 1. Phase 11 — Live Hackathon Demo Readiness Assessment

| Demo Dimension | Verified Behavior During Audit | Readiness Status |
| :--- | :--- | :--- |
| **Clean Cold-Start Experience** | Fresh PostgreSQL boot opens an **empty workspace (`0` projects)**. No one-click `seed-demo` script exists in `scripts/`. | **NOT READY WITHOUT SEEDER** |
| **Non-AI Deterministic Fallback** | `PAYCALC.cbl` + `PAYREC.cpy` parses (`9` vars, `6` rules), generates `7` Java 21 Maven files, compiles, and verifies **`34/34` `EQUIVALENT`** (`100.0%` match) inside real Docker GnuCOBOL & Java 21 containers with zero external LLM dependency. | **READY (HIGH STRENGTH)** |
| **Self-Healing Live Narrative (`v1 -> v2 -> v3`)** | Verified cleanly in `test_verification_real_tooling.py` (`task-2377`): shows rounding drift catching real GnuCOBOL vs Java discrepancy, enforces `409` human approval gate, creates immutable `v3`, recompiles, and passes regression. | **READY FOR SEEDING / DEMO** |
| **Overview Telemetry First Impression** | Top system banner renders **`"Docker Daemon: UNAVAILABLE"`** directly beside **`"34/34 Pass"`** because of the backend P1 `TypeError` in `health_service.py` / `system_info_service.py`. | **BLOCKER (MUST FIX BEFORE DEMO)** |
| **Dependency Flow Visual Clarity** | Column 2 (Java Adapters) is empty on `/dependencies` due to `"DEP-0001"` vs UUID key mismatch, and Light Mode selected node text fails contrast. | **HIGH VISUAL DEFECT** |
| **Browser DevTools Cleanliness** | Zero `console.error` calls, zero horizontal scroll (`overflow: false`), crisp Dark & Light themes—yet DevTools records `21` uncaught Monaco worker `ErrorEvent` Promise rejections. | **MODERATE RISK** |
| **Recovery Speed on Reset** | FastAPI + Docker prebuilt images (`codered26-*`, `legacyx-*`) start quickly once seeded; Vite dev server boots in seconds. | **GOOD** |

---

## 2. Phase 12 — PS 01 Competitive Evaluation (10 Enterprise Capabilities)

| # | Evaluation Criterion | Audit Verdict | Honest Evidence-Based Assessment |
| :---: | :--- | :---: | :--- |
| 1 | **COBOL Ingestion & Parsing Depth** | **Strong (`8.5/10`)** | Deterministic lexer/AST across `18` fixtures (`13` domains), copybook resolution (`PAYREC.cpy`), variable/PIC extraction (`9` vars on `PAYCALC`), SHA-256 ingestion fingerprints. Narrower on heavy CICS/DB2 mainframe dialected idioms. |
| 2 | **Intermediate Representation & Rule Clarity** | **Strong (`8.5/10`)** | Structured IR + deterministic rule extractor (`6` rules cleanly separated, tagged, source-line mapped) rendered in interactive AST/Rule views. |
| 3 | **Target Java 21 Code Quality** | **Moderate-Strong (`8.0/10`)** | Clean Maven package (`pom.xml`, `CobolDecimal`, `CobolString`, `PaycalcState`, smoke test) compiles cleanly under JDK 21; needs cleanup on `_translate_condition` silent `true` fallback (`line 716`). |
| 4 | **Real Functional Equivalence Verification** | **Differentiator (`9.5/10`)** | **Real GnuCOBOL vs real JDK 21 inside isolated non-root Docker containers**, normalized stdout + exit code + exact-scale numeric comparison (`GROSS-PAY=0000000.00` vs `0.00` -> `EQUIVALENT`), NOT mocked string similarity. Currently marred only by Overview's false `"Docker Daemon: UNAVAILABLE"` readout. |
| 5 | **AI Self-Healing Safety & Determinism** | **Differentiator (`9.0/10`)** | Explicit separation between AI/RCA diagnosis hypothesis and execution; strict **`409` pre-approval gate** prevents auto-patching production migrations and creates immutable `v3` revisions. |
| 6 | **Source-to-Target & Test Traceability** | **Moderate-Strong (`8.0/10`)** | Captures full `COBOL Statement -> Rule -> Java Artifact -> Test Case -> Verification` links, though UI coverage readout (`16.7%` mapped vs `5/6` tested) needs semantic unification. |
| 7 | **Enterprise Audit & Governance Evidence** | **Strong (`8.5/10`)** | SHA-256 hash-chained `AuditEvent` ledger (`81/81 VERIFIED`), 4-role RBAC + project ownership (`401`/`403`/`429` proven live), downloadable `8,835`-byte ZIP (`evidence_report.json/.html`, `manifest.json`, `SHA256SUMS.txt`, zero secrets). Needs multi-worker PG advisory lock fix in `ledger.py`. |
| 8 | **Workstation UI/UX Craft (M9.1)** | **Moderate-Strong (`7.5/10`)** | Distinct *Obsidian Graphite* / *Porcelain Light* identity (`⌘K` Command Palette, split studio, zero horizontal overflow across 4 viewports). Hurt by `DependencyFlowGraph` missing Java column, Light-mode contrast defect on selected node, Monaco worker Promise rejections, and `4.24MB` bundle warning. |
| 9 | **Production Packaging & Security Posture** | **Moderate (`7.0/10`)** | Non-root runtime Dockerfiles, hardened `.prod.yml`, scrypt/JWT/revocation, CI assertions. Held back by unimplemented prod verification worker (`docker.sock` absent in prod Compose), TLS template not active in Compose, and absent `.git` repository. |
| 10 | **Hackathon Judge Demo Readiness** | **Moderate-Low (`6.0/10`)** | Core engine is genuinely impressive and passes `62/62` backend tests + live E2E + live RBAC, **but** no automated demo seeder exists and Overview shows `"Docker Daemon: UNAVAILABLE"` on first load. **Fixing M10 lifts judge readiness from `~60%` to `~90%+`.** |

---

## 3. Top Strategic Differentiators vs Risks for *CODERED'26 × Unisys*

### Why LEGACYX Can Win PS 01
1. **Proof Over Plausibility**: Unlike naive LLM code wrappers that only show syntax translation, LEGACYX compiles and executes **real COBOL binaries (`cobc`) alongside real Java 21 Maven builds** inside isolated Docker containers and compares fixed-point `BigDecimal` scales deterministically.
2. **Fail-Closed AI Governance**: Enforces human approval (`409` lock), preserves immutable version lineage (`v1 -> v2 -> v3`), verifies 4-role separation of duties (`ENGINEER` cannot self-approve or export; `REVIEWER` approves), and exports signed/checksummed compliance ZIP bundles.

### What Could Trip the Judges If Left Unfixed
1. Clicking onto `/` and seeing **"Docker Daemon: UNAVAILABLE"** in amber/red right next to **"34/34 Pass"** immediately destroys technical trust.
2. Booting a clean machine and landing on an **empty `0`-project Dashboard** forces manual upload delays during a strict 5-minute pitch slot.
3. Opening `/dependencies` in Light Mode or inspecting DevTools exposes the empty Java Adapter graph column and `21` Monaco worker errors.
