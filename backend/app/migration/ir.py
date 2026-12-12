"""Versioned, Java-independent Migration Intermediate Representation (Migration IR)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import (
    DivisionSummaryIR,
    FileDescriptorIR,
    ParagraphIR,
    SectionIR,
    SourceSpan,
)

MIGRATION_IR_VERSION = "1.0.0"


class MigrationRuleBinding(BaseModel):
    """Links an M3 BusinessRule to the Migration IR node it governs."""

    rule_id: str
    rule_code: str
    rule_name: str
    rule_category: str
    ir_node_ids: list[str] = Field(default_factory=list)
    source_references: list[SourceSpan] = Field(default_factory=list)


class MigrationVariableIR(BaseModel):
    """Language-neutral variable node with normalized initial value and precision."""

    id: str
    name: str
    level: int
    section: str
    parent_name: str | None = None
    is_group: bool = False
    pic_raw: str | None = None
    canonical_type: str
    digits: int | None = None
    scale: int | None = None
    length: int | None = None
    signed: bool = False
    usage: str = "DISPLAY"
    initial_value_kind: str = "NONE"  # NONE | ZERO | SPACE | NUMERIC | STRING
    initial_value_literal: str | None = None
    occurs_max: int | None = None
    redefines: str | None = None
    conditions_88: list[dict[str, Any]] = Field(default_factory=list)
    source_span: SourceSpan


class MigrationDependencyIR(BaseModel):
    """Program-level dependency extracted for adapter planning."""

    target: str
    relationship_type: str
    is_internal: bool = False
    source_span: SourceSpan | None = None


class MigrationUnitIR(BaseModel):
    """Complete Migration IR for a single COBOL compilation unit."""

    program_id: str
    source_filename: str
    source_format: str
    source_sha256: str
    divisions: dict[str, DivisionSummaryIR] = Field(default_factory=dict)
    variables: list[MigrationVariableIR] = Field(default_factory=list)
    files: list[FileDescriptorIR] = Field(default_factory=list)
    sections: list[SectionIR] = Field(default_factory=list)
    paragraphs: list[ParagraphIR] = Field(default_factory=list)
    business_rules: list[MigrationRuleBinding] = Field(default_factory=list)
    dependencies: list[MigrationDependencyIR] = Field(default_factory=list)
    unsupported_constructs: list[dict[str, Any]] = Field(default_factory=list)
    supportability_tier: str = "AUTO_MIGRATABLE"


class MigrationIR(BaseModel):
    """Project-wide versioned Migration IR."""

    migration_ir_version: str = MIGRATION_IR_VERSION
    project_id: str
    units: list[MigrationUnitIR] = Field(default_factory=list)
