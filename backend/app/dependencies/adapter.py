"""Dependency Modernization Adapter analyzing COPY, DISPLAY, CALL, File I/O, and Mainframe Blockers."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import SourceSpan
from app.migration.ir import MigrationIR, MigrationUnitIR


class DependencyAdapterDecision(BaseModel):
    """Modernization classification and target strategy for a legacy dependency."""

    source_dependency: str
    dependency_kind: str  # COPYBOOK | DISPLAY | SEQUENTIAL_FILE | INTERNAL_CALL | EXTERNAL_CALL | DB2 | CICS | IMS | VSAM | JCL
    support_level: str  # AUTOMATED | ADAPTER_STUB_REQUIRED | UNSUPPORTED_BLOCKER
    target_java_strategy: str
    recommendation: str
    source_span: SourceSpan | None = None


class DependencyMigrationPlan(BaseModel):
    """Project-wide dependency modernization assessment."""

    decisions: list[DependencyAdapterDecision] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def analyze_migration_dependencies(migration_ir: MigrationIR) -> DependencyMigrationPlan:
    """Evaluate every COBOL dependency honestly, flagging mainframe blockers explicitly."""
    decisions: list[DependencyAdapterDecision] = []
    blockers: list[str] = []
    warnings: list[str] = []

    for unit in migration_ir.units:
        for dep in unit.dependencies:
            rel = dep.relationship_type
            tgt = dep.target

            if rel == "COPY":
                decisions.append(
                    DependencyAdapterDecision(
                        source_dependency=tgt,
                        dependency_kind="COPYBOOK",
                        support_level="AUTOMATED",
                        target_java_strategy=f"Shared Java model/state class generated from copybook '{tgt}'.",
                        recommendation="Include generated model class in project model package.",
                        source_span=dep.source_span,
                    )
                )
            elif rel == "MISSING_COPY":
                msg = f"Missing copybook '{tgt}' blocks complete data-layout migration for {unit.program_id}."
                blockers.append(msg)
                decisions.append(
                    DependencyAdapterDecision(
                        source_dependency=tgt,
                        dependency_kind="COPYBOOK",
                        support_level="UNSUPPORTED_BLOCKER",
                        target_java_strategy="Cannot generate accurate fields without copybook definition.",
                        recommendation="Upload missing copybook and re-run analysis before migrating.",
                        source_span=dep.source_span,
                    )
                )
            elif rel == "CALL":
                if dep.is_internal:
                    decisions.append(
                        DependencyAdapterDecision(
                            source_dependency=tgt,
                            dependency_kind="INTERNAL_CALL",
                            support_level="ADAPTER_STUB_REQUIRED",
                            target_java_strategy="Java service method call across migrated program classes.",
                            recommendation="Verify LINKAGE BY REFERENCE parameter mutation semantics.",
                            source_span=dep.source_span,
                        )
                    )
                else:
                    msg = f"External CALL '{tgt}' in {unit.program_id} requires an explicit service adapter."
                    warnings.append(msg)
                    decisions.append(
                        DependencyAdapterDecision(
                            source_dependency=tgt,
                            dependency_kind="EXTERNAL_CALL",
                            support_level="ADAPTER_STUB_REQUIRED",
                            target_java_strategy="Generated interface boundary stub throwing UnsupportedOperationException until bound.",
                            recommendation=f"Provide Java implementation for external program '{tgt}'.",
                            source_span=dep.source_span,
                        )
                    )
            elif rel == "FILE_IO":
                msg = f"File I/O resource '{tgt}' in {unit.program_id} uses legacy FD/OPEN/READ/WRITE semantics."
                warnings.append(msg)
                decisions.append(
                    DependencyAdapterDecision(
                        source_dependency=tgt,
                        dependency_kind="SEQUENTIAL_FILE",
                        support_level="ADAPTER_STUB_REQUIRED",
                        target_java_strategy="Java NIO / RecordReader-RecordWriter interface boundary (requires manual record-layout binding).",
                        recommendation="Review file status codes, AT END handling, and fixed-width record serialization.",
                        source_span=dep.source_span,
                    )
                )
            elif rel == "DATABASE_REF":
                msg = f"Mainframe DB subsystem ({tgt}) in {unit.program_id} is not automatically migrated."
                blockers.append(msg)
                decisions.append(
                    DependencyAdapterDecision(
                        source_dependency=tgt,
                        dependency_kind="DB2",
                        support_level="UNSUPPORTED_BLOCKER",
                        target_java_strategy="Requires explicit JDBC/Spring Data repository abstraction.",
                        recommendation="Extract SQL/IMS queries into a dedicated PostgreSQL repository adapter.",
                        source_span=dep.source_span,
                    )
                )
            elif rel == "EXTERNAL_INTERFACE":
                msg = f"CICS / online transaction interface ({tgt}) in {unit.program_id} is unsupported for auto-migration."
                blockers.append(msg)
                decisions.append(
                    DependencyAdapterDecision(
                        source_dependency=tgt,
                        dependency_kind="CICS",
                        support_level="UNSUPPORTED_BLOCKER",
                        target_java_strategy="Requires REST controller / transaction boundary redesign.",
                        recommendation="Replace EXEC CICS BMS/transaction calls with explicit service interfaces.",
                        source_span=dep.source_span,
                    )
                )

    return DependencyMigrationPlan(decisions=decisions, blockers=blockers, warnings=warnings)
