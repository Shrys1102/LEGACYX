# LEGACYX — COBOL-to-Java Migration Specification

This specification defines how LEGACYX parses legacy COBOL, constructs its Canonical Intermediate Representation (IR), models extracted business rules, maps COBOL constructs to Java 21, and handles unsupported syntax without silent logic loss.

---

## 1. COBOL Parsing Strategy

Legacy COBOL cannot be fed raw into an AST parser or LLM because formatting rules, column boundaries, and `COPY` directives transform token meaning before parsing. LEGACYX uses a **four-stage deterministic pipeline**:

### Stage 1: Format Normalization & Line Mapping
- Supports **Fixed Format** (columns 1–6 sequence area ignored, col 7 indicator `*`/`/` comment, `-` continuation, `D` debug, cols 8–72 Area A/B code, cols 73–80 identification ignored) and **Free Format** (`>>SOURCE FORMAT FREE`).
- Maintains a `SourceOriginMap` for every normalized logical line (`normalized_line -> {original_file, original_line}`).

### Stage 2: Deterministic Copybook Resolution (`COPY ... REPLACING`)
- Resolves `COPY <member>` (and `OF/IN <library>`) against discovered `.cpy` files.
- Evaluates `REPLACING ==pseudo-text== BY ==replacement==` deterministically before syntax analysis.
- Detects circular `COPY` chains and missing copybooks (`MISSING_COPYBOOK` blocking diagnostic).

### Stage 3: Compiler Syntax Validation (`cobc`)
- Invokes `cobc -fsyntax-only` (in an isolated container) with dialect flags (`-std=cobol85` / `-std=ibm` / `-std=default`) to catch malformed syntax and resolve compiler diagnostics early.

### Stage 4: Canonical AST Extraction
- Parses `IDENTIFICATION`, `ENVIRONMENT`, `DATA` (`FILE`, `WORKING-STORAGE`, `LOCAL-STORAGE`, `LINKAGE`), and `PROCEDURE` divisions into a typed Python AST:
  - Data items retain level numbers (`01`–`49`, `66`, `77`, `88`), `PIC` clauses, `USAGE` (`DISPLAY`, `COMP`, `COMP-3`, `COMP-5`), `SIGN` clauses, `OCCURS` bounds, and `REDEFINES` targets.
  - Procedure division retains `SECTION`s, `PARAGRAPH`s, statements (`MOVE`, `COMPUTE`, `ADD`, `SUBTRACT`, `MULTIPLY`, `DIVIDE`, `IF`, `EVALUATE`, `PERFORM`, `CALL`, `OPEN`, `READ`, `WRITE`, `CLOSE`, `STOP RUN`, `GOBACK`), and exact source spans.

---

## 2. Canonical Intermediate Representation (IR)

The Canonical IR is a versioned, language-neutral Pydantic schema (`ir_version: "1.0"`) persisted as JSONB in PostgreSQL.

```json
{
  "ir_version": "1.0",
  "program_id": "PAYCALC",
  "source_file": "PAYCALC.cbl",
  "dialect": "COBOL-85",
  "supportability": {
    "tier": "AUTO_MIGRATABLE",
    "unsupported_constructs": []
  },
  "data_items": [
    {
      "id": "DATA-001",
      "name": "WS-HOURS-WORKED",
      "level": 5,
      "section": "WORKING-STORAGE",
      "pic_raw": "9(3)V99",
      "canonical_type": "DECIMAL",
      "digits": 5,
      "scale": 2,
      "signed": false,
      "usage": "DISPLAY",
      "default_value": "0.00",
      "source_span": { "file": "PAYCALC.cpy", "start_line": 12, "end_line": 12 }
    },
    {
      "id": "DATA-002",
      "name": "EMP-FULL-TIME",
      "level": 88,
      "parent_name": "EMP-STATUS-CODE",
      "condition_values": ["F", "P"],
      "source_span": { "file": "PAYCALC.cpy", "start_line": 18, "end_line": 18 }
    }
  ],
  "files": [
    {
      "logical_name": "EMP-FILE",
      "organization": "SEQUENTIAL",
      "access_mode": "SEQUENTIAL",
      "record_name": "EMP-RECORD"
    }
  ],
  "paragraphs": [
    {
      "id": "PARA-2000",
      "name": "2000-CALC-PAY",
      "calls_paragraphs": ["2100-OVERTIME-CALC"],
      "reads": ["WS-HOURS-WORKED", "WS-HOURLY-RATE"],
      "writes": ["WS-GROSS-PAY"],
      "statements": [ ... ],
      "source_span": { "file": "PAYCALC.cbl", "start_line": 110, "end_line": 135 }
    }
  ],
  "call_graph_edges": [
    { "caller": "PAYCALC", "callee": "TAXUTIL", "using": ["WS-GROSS-PAY", "WS-TAX-AMT"] }
  ]
}
```

---

## 3. Business Rule Representation

Business rules sit between the IR and code generation, enabling domain experts to validate intent independently of syntax:

- **Deterministic Skeleton**: Static analysis extracts every decision node (`IF`, `EVALUATE`, `88`-level test) and state mutation (`COMPUTE`, `MOVE`) along with exact input/output variable sets and `source_spans`.
- **AI Semantic Enrichment**: The Rule Extractor Agent adds business-meaningful `title`, `category` (`VALIDATION`, `COMPENSATION_CALCULATION`, `ELIGIBILITY`, `ROUTING`, `AGGREGATION`), `statement`, and `edge_cases`, constrained to cite only verified IR variable names and spans.
- **Lifecycle States**: `DRAFT -> PENDING_REVIEW -> APPROVED | REJECTED`.

---

## 4. COBOL-to-Java 21 Mapping Strategy

### 4.1 Data Type Mapping

| COBOL Construct | Java 21 Target | Semantic & Precision Notes |
| :--- | :--- | :--- |
| `PIC 9(n)` (`n <= 9`, no `V`) | `int` / `long` (or `CobolNumeric`) | Overflow/truncation behavior preserved via explicit modulo/range helper if arithmetic exceeds `PIC` digits |
| `PIC S9(n)V9(m)` (`DISPLAY`, `COMP-3`, `COMP`) | `java.math.BigDecimal` | Scale fixed to `m`; COBOL default truncation uses `RoundingMode.DOWN` unless `ROUNDED` is present (`RoundingMode.HALF_UP`) |
| `PIC X(n)` / `PIC A(n)` | `String` + `CobolString` helper | Fixed-width right-padding with spaces / truncation to length `n` when interacting with record I/O or comparisons |
| `01` Group Record / Copybook | Java `record` or mutable state DTO | Hierarchical nested records when sub-groups exist |
| `88` Level Condition Name | `boolean is<Condition>()` / `enum` | Generated as pure predicate methods on the owning DTO/state class |
| `OCCURS n TIMES` / `DEPENDING ON` | `List<T>` / fixed-capacity array | 1-based COBOL indexing explicitly converted to 0-based Java (`idx - 1`) with bounds checks |
| `REDEFINES` | Typed Overlay View Wrapper | Explicit serializer/deserializer view over shared byte/char buffer; never raw `Object` casting |

### 4.2 Control Flow & Statement Mapping

| COBOL Construct | Java 21 Target | Notes |
| :--- | :--- | :--- |
| `PARAGRAPH` / `SECTION` | Private/package-private methods | Named cleanly (e.g., `calcPay()` from `2000-CALC-PAY`), preserving provenance comments |
| `PERFORM para` | Method call `para()` | Straightforward call |
| `PERFORM para THRU para-end` | Consolidated scoped method | Extracted into single cohesive method covering paragraph range |
| `PERFORM VARYING ... UNTIL` | Standard `for` / `while` loop | Preserves `TEST BEFORE` (default `while`) vs `TEST AFTER` (`do ... while`) semantics |
| `EVALUATE ... WHEN` | Java 21 `switch` or `if/else if` chain | `EVALUATE TRUE` maps cleanly to ordered `if/else if` |
| `COMPUTE` / `ADD` / `SUBTRACT` / `MULTIPLY` / `DIVIDE` | `BigDecimal` arithmetic + `ON SIZE ERROR` try/handler | Preserves intermediate precision and `ROUNDED` vs truncation semantics |
| `MOVE CORR` | Explicit field-by-field mapper | Resolved deterministically from IR field name intersection |
| `CALL 'SUBPROG' USING ...` | Interface/service method invocation | `BY REFERENCE` parameters mapped to mutable wrapper or returned result record |
| `OPEN / READ / WRITE / CLOSE` | `RecordReader<T>` / `RecordWriter<T>` | Abstracted behind repository/stream interfaces with deterministic file adapter for differential testing |

---

## 5. Unsupported Syntax & Dialect Handling

LEGACYX **never silently ignores or guesses** unsupported COBOL constructs. During Stage 4 (AST/Static Analysis), every program is assigned a supportability tier:

1. **`AUTO_MIGRATABLE`**: 100% of constructs map cleanly to Canonical IR and Java 21.
2. **`PARTIAL_STUB_REQUIRED`**: Core business logic is migratable, but isolated statements require human-defined interface stubs (e.g., external `CALL` to missing proprietary subprogram).
3. **`UNSUPPORTED`**: Program relies on runtime subsystems outside the supported ANSI-85 / batch migration scope.

### Explicit Unsupported / Guarded Construct Matrix

| Construct / Feature | Classification | Platform Behavior |
| :--- | :--- | :--- |
| `EXEC CICS ... END-EXEC` (online terminal/BMS transaction control) | `UNSUPPORTED` (or `PARTIAL_STUB_REQUIRED` if isolated) | Emits `UNSUPPORTED_CONSTRUCT` diagnostic with file/line; blocks auto-migration unless architect maps CICS block to a stubbed service boundary |
| `EXEC DLI ...` (IMS hierarchical DB calls) | `UNSUPPORTED` | Blocks auto-migration; flagged in supportability report |
| `EXEC SQL ... END-EXEC` (embedded DB2/Oracle SQL) | `PARTIAL_STUB_REQUIRED` | Extracts raw SQL block + host variables into a `SqlRepository` interface stub for manual/future JDBC mapping |
| `ALTER <para> TO PROCEED TO ...` (self-modifying control flow) | `UNSUPPORTED` | Hard-rejected; unsafe dynamic jump cannot be deterministically migrated without manual refactoring |
| Unstructured `GO TO` spaghetti / `GO TO ... DEPENDING ON` crossing paragraphs | `PARTIAL_STUB_REQUIRED` / `UNSUPPORTED` | Intra-paragraph exit `GO TO` is normalized to early `return`; cross-paragraph unstructured `GO TO` networks trigger `UNSTRUCTURED_CONTROL_FLOW` warning/block |
| `SORT ... INPUT/OUTPUT PROCEDURE` | `PARTIAL_STUB_REQUIRED` | Simple `SORT ... USING/GIVING` maps to `List.sort`; procedural exits flagged for explicit review |
| Raw binary `COMP-3` / EBCDIC byte-level `REDEFINES` without explicit layout | `PARTIAL_STUB_REQUIRED` | Flagged as `OPAQUE_BINARY_OVERLAY` requiring explicit schema confirmation |
| `INSPECT ... TALLYING / REPLACING` (complex multi-phrase) | `SUPPORTED_WITH_VERIFICATION` | Mapped via dedicated `CobolString` helper and prioritized in automated equivalence test generation |

When a blocking `UNSUPPORTED` construct is detected, the API returns structured diagnostics (`file`, `start_line`, `end_line`, `reason`, `remediation_options`) and prevents false claims of automated migration.
