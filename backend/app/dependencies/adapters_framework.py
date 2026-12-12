"""Reusable M6 Dependency Modernization Adapter Framework & Concrete Adapters (Phase 7)."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from app.agents.migration_planner import to_camel_case, to_pascal_case
from app.analyzer.ir_schemas import ProgramIR
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.dependencies.discovery import DiscoveredDependencyItem
from app.migration.ir import MigrationIR
from app.migration.type_mapper import CobolTypeMapper


class GeneratedAdapterArtifact(BaseModel):
    """Concrete Java adapter interface/model/port generated for a dependency."""

    relative_path: str
    adapter_name: str
    artifact_kind: str  # COPYBOOK_MODEL | FILE_PORT | SQL_REPOSITORY | VSAM_STORE | CICS_GATEWAY
    sha256: str
    content: str


class AdapterExecutionOutput(BaseModel):
    """Structured output returned by each Dependency Modernization Adapter."""

    adapter_name: str
    dependency_id: str
    dependency_name: str
    category: str
    capabilities: list[str] = Field(default_factory=list)
    compatible: bool
    feasibility: str
    migration_plan_steps: list[str] = Field(default_factory=list)
    generated_artifacts: list[GeneratedAdapterArtifact] = Field(default_factory=list)
    validation_requirements: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    requires_human_review: bool = False


class BaseDependencyAdapter(ABC):
    """Common interface implemented by every LEGACYX dependency modernization adapter."""

    adapter_name: str
    supported_categories: tuple[str, ...]

    def identify(self, dependencies: list[DiscoveredDependencyItem]) -> list[DiscoveredDependencyItem]:
        return [d for d in dependencies if d.category in self.supported_categories]

    @abstractmethod
    def declare_capabilities(self) -> list[str]:
        """Declare exact modernization capabilities provided by this adapter."""

    @abstractmethod
    def assess_compatibility(self, dep: DiscoveredDependencyItem) -> tuple[bool, str]:
        """Assess whether the dependency is compatible with automated/partial generation."""

    @abstractmethod
    def plan_migration(self, dep: DiscoveredDependencyItem) -> list[str]:
        """Produce step-by-step migration plan for this dependency."""

    @abstractmethod
    def generate_code(
        self,
        *,
        dep: DiscoveredDependencyItem,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR | None,
        base_package: str,
    ) -> list[GeneratedAdapterArtifact]:
        """Generate Java interfaces/models/adapters where supported."""

    @abstractmethod
    def validation_requirements(self, dep: DiscoveredDependencyItem) -> list[str]:
        """Return explicit verification/validation obligations before sign-off."""

    @abstractmethod
    def warnings(self, dep: DiscoveredDependencyItem) -> list[str]:
        """Return explicit safety warnings and unsupported-behavior notes."""

    def execute_for_dependency(
        self,
        *,
        dep: DiscoveredDependencyItem,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR | None,
        base_package: str,
    ) -> AdapterExecutionOutput:
        compatible, feasibility = self.assess_compatibility(dep)
        artifacts = self.generate_code(
            dep=dep,
            analysis_bundle=analysis_bundle,
            migration_ir=migration_ir,
            base_package=base_package,
        )
        return AdapterExecutionOutput(
            adapter_name=self.adapter_name,
            dependency_id=dep.dependency_id,
            dependency_name=dep.name,
            category=dep.category,
            capabilities=self.declare_capabilities(),
            compatible=compatible,
            feasibility=feasibility,
            migration_plan_steps=self.plan_migration(dep),
            generated_artifacts=artifacts,
            validation_requirements=self.validation_requirements(dep),
            warnings=self.warnings(dep),
            requires_human_review=(dep.modernization_group != "AUTOMATICALLY_MIGRATED"),
        )


def _artifact(rel_path: str, adapter: str, kind: str, content: str) -> GeneratedAdapterArtifact:
    return GeneratedAdapterArtifact(
        relative_path=rel_path,
        adapter_name=adapter,
        artifact_kind=kind,
        sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        content=content,
    )


class CopybookAdapter(BaseDependencyAdapter):
    """Transforms resolved COBOL copybooks into typed Java model classes preserving order and PIC precision."""

    adapter_name = "CopybookAdapter"
    supported_categories = ("COPYBOOK",)

    def declare_capabilities(self) -> list[str]:
        return [
            "Generate typed Java record POJO preserving field order and PIC digits/scale",
            "Use BigDecimal for fractional numeric fields and fixed-width String helpers",
            "Preserve COBOL copybook line traceability comments",
        ]

    def assess_compatibility(self, dep: DiscoveredDependencyItem) -> tuple[bool, str]:
        ok = dep.metadata.get("status") == "RESOLVED"
        return ok, ("AUTOMATED" if ok else "UNSUPPORTED")

    def plan_migration(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            f"Resolve copybook fields from {dep.name}.",
            "Map PIC decimals to BigDecimal and PIC X(n) to fixed-width String.",
            "Emit reusable Java record class inside shared model package.",
        ]

    def generate_code(
        self,
        *,
        dep: DiscoveredDependencyItem,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR | None,
        base_package: str,
    ) -> list[GeneratedAdapterArtifact]:
        if dep.metadata.get("status") != "RESOLVED":
            return []
        cb_name = str(dep.metadata.get("copybook_name", dep.name)).split(".")[0]
        cls_name = f"{to_pascal_case(cb_name)}Record"
        pkg = f"{base_package}.dependencies.copybooks"
        rel = f"src/main/java/{pkg.replace('.', '/')}/{cls_name}.java"

        prog: ProgramIR | None = next(
            (p for p in analysis_bundle.program_irs if p.metadata.program_id == dep.related_program),
            None,
        )
        cb_res = str(dep.metadata.get("resolved_file") or "")
        mapper = CobolTypeMapper()
        fields_code: list[str] = []
        seen: set[str] = set()

        if prog:
            for item in prog.data_items:
                if item.name == "FILLER" or item.is_group or item.level in (66, 88):
                    continue
                if cb_res and cb_res not in item.source_span.file and cb_name.upper() not in item.source_span.file.upper():
                    continue
                fname = to_camel_case(item.name)
                if fname in seen:
                    continue
                seen.add(fname)
                jtype = "BigDecimal" if item.canonical_type.value == "NUMERIC_DECIMAL" else (
                    "int" if item.canonical_type.value == "NUMERIC_INTEGER" and (item.digits or 4) < 10 else (
                        "long" if item.canonical_type.value == "NUMERIC_INTEGER" else "String"
                    )
                )
                fields_code.append(
                    f"    // COBOL {item.name} PIC {item.pic_raw or 'N/A'} ({item.source_span.file}:{item.source_span.start_line})"
                )
                fields_code.append(f"    public {jtype} {fname};")

        body = "\n".join(fields_code) if fields_code else "    // Copybook contains group/marker declarations only."
        code = (
            f"package {pkg};\n\n"
            f"import java.math.BigDecimal;\n\n"
            f"/** Migrated COPYBOOK model for {dep.name} (program {dep.related_program}). */\n"
            f"public class {cls_name} {{\n"
            f"{body}\n"
            f"}}\n"
        )
        return [_artifact(rel, self.adapter_name, "COPYBOOK_MODEL", code)]

    def validation_requirements(self, dep: DiscoveredDependencyItem) -> list[str]:
        return ["Verify field byte order and scale alignment against copybook source lines."]

    def warnings(self, dep: DiscoveredDependencyItem) -> list[str]:
        if dep.metadata.get("status") != "RESOLVED":
            return [f"Missing copybook '{dep.name}' blocked code generation."]
        return []


class SequentialFileAdapter(BaseDependencyAdapter):
    """Maps COBOL sequential FD/OPEN/READ/WRITE operations to Java NIO Port interfaces."""

    adapter_name = "SequentialFileAdapter"
    supported_categories = ("SEQUENTIAL_FILE",)

    def declare_capabilities(self) -> list[str]:
        return [
            "Generate typed SequentialRecordPort interface + NIO BufferedReader/Writer implementation",
            "Preserve record order, EOF AT END status ('10'), and success status ('00')",
        ]

    def assess_compatibility(self, dep: DiscoveredDependencyItem) -> tuple[bool, str]:
        return True, "PARTIAL"

    def plan_migration(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            f"Bind logical COBOL file '{dep.metadata.get('select_name', dep.name)}' to explicit Path parameter.",
            "Translate READ ... AT END loop to Optional<String> nextRecord() returning file status '10' on EOF.",
            "Translate WRITE record to BufferedWriter append + flush.",
        ]

    def generate_code(
        self,
        *,
        dep: DiscoveredDependencyItem,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR | None,
        base_package: str,
    ) -> list[GeneratedAdapterArtifact]:
        sel = str(dep.metadata.get("select_name") or dep.name)
        cls_name = f"{to_pascal_case(sel)}FilePort"
        pkg = f"{base_package}.dependencies.files"
        rel = f"src/main/java/{pkg.replace('.', '/')}/{cls_name}.java"
        code = f"""package {pkg};

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Optional;

/**
 * Generated Sequential File Adapter for COBOL SELECT {sel} (ASSIGN TO {dep.name}).
 * Preserves sequential ordering and 2-byte COBOL FILE STATUS semantics ("00", "10"=EOF, "35"=NOT_FOUND).
 */
public class {cls_name} implements AutoCloseable {{

    private BufferedReader reader;
    private BufferedWriter writer;
    private String lastFileStatus = "00";

    public String getLastFileStatus() {{
        return lastFileStatus;
    }}

    public void openInput(Path path) throws IOException {{
        if (!Files.exists(path)) {{
            lastFileStatus = "35";
            throw new IOException("COBOL FILE STATUS 35: Input file missing: " + path);
        }}
        this.reader = Files.newBufferedReader(path, StandardCharsets.UTF_8);
        this.lastFileStatus = "00";
    }}

    public void openOutput(Path path) throws IOException {{
        this.writer = Files.newBufferedWriter(path, StandardCharsets.UTF_8);
        this.lastFileStatus = "00";
    }}

    public Optional<String> readNext() throws IOException {{
        if (reader == null) {{
            throw new IllegalStateException("File not opened for INPUT");
        }}
        String line = reader.readLine();
        if (line == null) {{
            lastFileStatus = "10";
            return Optional.empty();
        }}
        lastFileStatus = "00";
        return Optional.of(line);
    }}

    public void writeRecord(String formattedRecord) throws IOException {{
        if (writer == null) {{
            throw new IllegalStateException("File not opened for OUTPUT");
        }}
        writer.write(formattedRecord);
        writer.newLine();
        lastFileStatus = "00";
    }}

    @Override
    public void close() throws IOException {{
        if (reader != null) reader.close();
        if (writer != null) writer.close();
        lastFileStatus = "00";
    }}
}}
"""
        return [_artifact(rel, self.adapter_name, "FILE_PORT", code)]

    def validation_requirements(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            "Test empty input file (FILE STATUS '10' immediate AT END).",
            "Test multi-record ordering and fixed-width record preservation.",
        ]

    def warnings(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [f"Verify external dataset mapping for ASSIGN TO {dep.name} before container deployment."]


class Db2SqlAdapter(BaseDependencyAdapter):
    """Extracts embedded EXEC SQL into a typed Java repository interface without inventing DB credentials."""

    adapter_name = "Db2SqlAdapter"
    supported_categories = ("DB2_SQL",)

    def declare_capabilities(self) -> list[str]:
        return [
            "Extract embedded EXEC SQL statements into documented Java repository interface",
            "Flag cursor lifecycle, SQLCA handling, and transaction scopes for architect review",
            "Zero credential invention or unapproved SQL execution",
        ]

    def assess_compatibility(self, dep: DiscoveredDependencyItem) -> tuple[bool, str]:
        return True, "MANUAL_REVIEW"

    def plan_migration(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            "Review extracted EXEC SQL predicates and host variable bindings (:WS-...).",
            "Create PostgreSQL target tables matching DB2 DDL outside automated migration.",
            "Implement generated Java repository interface using Spring JDBC / Data JPA with explicit transaction boundaries.",
        ]

    def generate_code(
        self,
        *,
        dep: DiscoveredDependencyItem,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR | None,
        base_package: str,
    ) -> list[GeneratedAdapterArtifact]:
        cls_name = f"{to_pascal_case(dep.related_program)}SqlRepository"
        pkg = f"{base_package}.dependencies.sql"
        rel = f"src/main/java/{pkg.replace('.', '/')}/{cls_name}.java"
        sql_comments = "\n".join(f" * EXEC SQL: {s.splitlines()[0][:100]}" for s in dep.raw_snippets[:4])
        code = f"""package {pkg};

import java.math.BigDecimal;
import java.util.Optional;

/**
 * Generated DB2 / Embedded SQL Repository boundary for COBOL program {dep.related_program}.
 * LEGACYX_REVIEW_REQUIRED: Do NOT execute without verified target schema, DataSource, and transaction configuration.
{sql_comments}
 */
public interface {cls_name} {{

    /**
     * Implement query replacement using parameterized PreparedStatement / JdbcTemplate (no string concatenation).
     */
    Optional<BigDecimal> fetchAccountBalance(String accountId);
}}
"""
        return [_artifact(rel, self.adapter_name, "SQL_REPOSITORY", code)]

    def validation_requirements(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            "Architect review of DB2 -> PostgreSQL isolation level and COMMIT/ROLLBACK boundaries.",
            "SQLCODE=100 (NOT FOUND) parity test against target schema.",
        ]

    def warnings(self, dep: DiscoveredDependencyItem) -> list[str]:
        warns = ["Embedded DB2 SQL requires human schema mapping and repository implementation."]
        if dep.metadata.get("has_cursor"):
            warns.append("CURSOR lifecycle (DECLARE/OPEN/FETCH/CLOSE) detected; verify ResultSet streaming semantics.")
        return warns


class VsamAdapter(BaseDependencyAdapter):
    """Detects VSAM KSDS/RRDS indexed/relative access patterns and generates storage abstraction recommendations."""

    adapter_name = "VsamAdapter"
    supported_categories = ("INDEXED_FILE_VSAM", "RELATIVE_FILE")

    def declare_capabilities(self) -> list[str]:
        return [
            "Detect KSDS/RRDS keys, organization, and random/dynamic I/O patterns",
            "Generate Java VsamKeyStore abstraction interface + explicit modernization warnings",
        ]

    def assess_compatibility(self, dep: DiscoveredDependencyItem) -> tuple[bool, str]:
        return False, "MANUAL_REVIEW"

    def plan_migration(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            "Audit KSDS RECORD KEY / ALTERNATE KEY uniqueness and browse order.",
            "Design indexed PostgreSQL table or key-value store backing generated VsamKeyStore.",
            "Map READ KEY / START / REWRITE / DELETE to transactional repository operations.",
        ]

    def generate_code(
        self,
        *,
        dep: DiscoveredDependencyItem,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR | None,
        base_package: str,
    ) -> list[GeneratedAdapterArtifact]:
        cls_name = f"{to_pascal_case(dep.related_program)}VsamKeyStore"
        pkg = f"{base_package}.dependencies.vsam"
        rel = f"src/main/java/{pkg.replace('.', '/')}/{cls_name}.java"
        code = f"""package {pkg};

import java.util.Optional;

/**
 * Generated VSAM storage abstraction for {dep.name} ({dep.category}).
 * LEGACYX_UNSUPPORTED_AUTO: KSDS/RRDS semantics require explicit key/index migration design.
 */
public interface {cls_name}<T> {{
    Optional<T> readByKey(String recordKey);
    void rewrite(String recordKey, T record);
    void deleteByKey(String recordKey);
}}
"""
        return [_artifact(rel, self.adapter_name, "VSAM_STORE", code)]

    def validation_requirements(self, dep: DiscoveredDependencyItem) -> list[str]:
        return ["Verify primary/alternate key ordering and INVALID KEY status ('22'/'23') parity."]

    def warnings(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            f"VSAM {dep.category} cannot be automatically migrated without record key and concurrency analysis."
        ]


class CicsAdapter(BaseDependencyAdapter):
    """Identifies EXEC CICS commands and proposes explicit REST/Service boundary architecture."""

    adapter_name = "CicsAdapter"
    supported_categories = ("CICS",)

    def declare_capabilities(self) -> list[str]:
        return [
            "Inventory EXEC CICS commands (SEND MAP, LINK, XCTL, RETURN)",
            "Propose REST controller / TX boundary gateway specification without faking online execution",
        ]

    def assess_compatibility(self, dep: DiscoveredDependencyItem) -> tuple[bool, str]:
        return False, "UNSUPPORTED"

    def plan_migration(self, dep: DiscoveredDependencyItem) -> list[str]:
        return [
            "Separate BMS terminal presentation (SEND/RECEIVE MAP) into modern API DTOs + React UI.",
            "Replace CICS LINK/XCTL with synchronous REST or Spring Service invocation.",
            "Map CICS SYNCPOINT transactional boundaries to Spring @Transactional services.",
        ]

    def generate_code(
        self,
        *,
        dep: DiscoveredDependencyItem,
        analysis_bundle: ProjectAnalysisBundle,
        migration_ir: MigrationIR | None,
        base_package: str,
    ) -> list[GeneratedAdapterArtifact]:
        cls_name = f"{to_pascal_case(dep.related_program)}CicsGateway"
        pkg = f"{base_package}.dependencies.cics"
        rel = f"src/main/java/{pkg.replace('.', '/')}/{cls_name}.java"
        code = f"""package {pkg};

/**
 * Architecture boundary specification for CICS program {dep.related_program}.
 * LEGACYX_UNSUPPORTED_AUTO: Do NOT replace CICS transaction/BMS semantics with plain batch code.
 */
public interface {cls_name} {{
    void handleOnlineTransaction(String mapName, Object commareaDto);
}}
"""
        return [_artifact(rel, self.adapter_name, "CICS_GATEWAY", code)]

    def validation_requirements(self, dep: DiscoveredDependencyItem) -> list[str]:
        return ["Manual transaction-boundary, COMMAREA DTO contract, and screen-flow re-architecture review."]

    def warnings(self, dep: DiscoveredDependencyItem) -> list[str]:
        return ["EXEC CICS commands are unsupported for automatic translation and remain blocked until redesigned."]


def get_registered_adapters() -> list[BaseDependencyAdapter]:
    return [
        CopybookAdapter(),
        SequentialFileAdapter(),
        Db2SqlAdapter(),
        VsamAdapter(),
        CicsAdapter(),
    ]
