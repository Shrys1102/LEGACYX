"""Versioned Canonical Intermediate Representation (IR) schemas for LEGACYX.

This IR is independent of the underlying parser implementation (e.g., cobol-py,
ProLeap, or GnuCOBOL) and preserves exact source file, line, and column mappings.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

IR_VERSION = "1.0.0"


class DataTypeCategory(str, Enum):
    GROUP = "GROUP"
    NUMERIC_INTEGER = "NUMERIC_INTEGER"
    NUMERIC_DECIMAL = "NUMERIC_DECIMAL"
    ALPHANUMERIC = "ALPHANUMERIC"
    ALPHABETIC = "ALPHABETIC"
    EDITED = "EDITED"
    CONDITION_88 = "CONDITION_88"
    INDEX = "INDEX"
    POINTER = "POINTER"
    UNKNOWN = "UNKNOWN"


class SupportClassification(str, Enum):
    SUPPORTED = "SUPPORTED"
    PARTIAL = "PARTIAL"
    UNSUPPORTED = "UNSUPPORTED"


class SourceSpan(BaseModel):
    """Exact source provenance anchor preserved on every IR node."""

    file: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    start_column: int | None = None
    end_column: int | None = None
    source_text: str | None = None


class Condition88IR(BaseModel):
    """COBOL level-88 condition name attached to a parent data item."""

    name: str
    values: list[str] = Field(default_factory=list)
    source_span: SourceSpan


class DataItemIR(BaseModel):
    """Canonical representation of a DATA DIVISION entry."""

    id: str
    name: str
    level: int
    section: str  # WORKING-STORAGE | LOCAL-STORAGE | LINKAGE | FILE
    parent_name: str | None = None
    is_group: bool = False
    pic_raw: str | None = None
    canonical_type: DataTypeCategory = DataTypeCategory.UNKNOWN
    digits: int | None = None
    scale: int | None = None
    length: int | None = None
    signed: bool = False
    usage: str = "DISPLAY"
    value_clause: str | None = None
    occurs_min: int | None = None
    occurs_max: int | None = None
    occurs_depending_on: str | None = None
    redefines: str | None = None
    renames_target: str | None = None
    renames_thru: str | None = None
    conditions_88: list[Condition88IR] = Field(default_factory=list)
    source_span: SourceSpan


class FileDescriptorIR(BaseModel):
    """SELECT / ASSIGN / FD metadata from ENVIRONMENT and DATA divisions."""

    logical_name: str
    assign_to: str | None = None
    organization: str | None = None
    access_mode: str | None = None
    file_status_var: str | None = None
    record_names: list[str] = Field(default_factory=list)
    source_span: SourceSpan


class ExpressionIR(BaseModel):
    """Parsed expression or condition representation."""

    raw_text: str
    identifiers: list[str] = Field(default_factory=list)
    literals: list[str] = Field(default_factory=list)
    operators: list[str] = Field(default_factory=list)


class BranchIR(BaseModel):
    """Structured conditional branch inside IF or EVALUATE statements."""

    kind: str  # THEN | ELSE | WHEN | WHEN_OTHER
    condition: ExpressionIR | None = None
    statements: list[StatementIR] = Field(default_factory=list)
    source_span: SourceSpan | None = None


class StatementIR(BaseModel):
    """Canonical representation of a COBOL PROCEDURE DIVISION statement."""

    id: str
    statement_type: str
    verb: str
    support_status: SupportClassification = SupportClassification.SUPPORTED
    support_note: str | None = None
    targets: list[str] = Field(default_factory=list)
    reads: list[str] = Field(default_factory=list)
    expressions: list[ExpressionIR] = Field(default_factory=list)
    condition: ExpressionIR | None = None
    loop_spec: dict[str, Any] | None = None
    call_target: str | None = None
    file_target: str | None = None
    perform_targets: list[str] = Field(default_factory=list)
    goto_targets: list[str] = Field(default_factory=list)
    rounded: bool = False
    operands_spec: dict[str, Any] | None = None
    on_size_error: list[StatementIR] = Field(default_factory=list)
    branches: list[BranchIR] = Field(default_factory=list)
    children: list[StatementIR] = Field(default_factory=list)
    source_span: SourceSpan


BranchIR.model_rebuild()
StatementIR.model_rebuild()


class ParagraphIR(BaseModel):
    """COBOL paragraph containing ordered statements."""

    id: str
    name: str
    section_name: str | None = None
    statements: list[StatementIR] = Field(default_factory=list)
    performs: list[str] = Field(default_factory=list)
    reads: list[str] = Field(default_factory=list)
    writes: list[str] = Field(default_factory=list)
    source_span: SourceSpan


class SectionIR(BaseModel):
    """COBOL PROCEDURE DIVISION section."""

    id: str
    name: str
    paragraphs: list[str] = Field(default_factory=list)
    source_span: SourceSpan


class DivisionSummaryIR(BaseModel):
    """Presence and source span of each COBOL division."""

    name: str
    present: bool
    source_span: SourceSpan | None = None


class ProgramMetadataIR(BaseModel):
    """Metadata identifying the parsed compilation unit."""

    program_id: str
    source_filename: str
    source_format: str
    parser_name: str
    parser_version: str
    source_sha256: str


class ProgramIR(BaseModel):
    """Complete parser-independent Intermediate Representation for a COBOL program."""

    ir_version: str = IR_VERSION
    metadata: ProgramMetadataIR
    divisions: dict[str, DivisionSummaryIR] = Field(default_factory=dict)
    files: list[FileDescriptorIR] = Field(default_factory=list)
    data_items: list[DataItemIR] = Field(default_factory=list)
    sections: list[SectionIR] = Field(default_factory=list)
    paragraphs: list[ParagraphIR] = Field(default_factory=list)
    copy_references: list[dict[str, Any]] = Field(default_factory=list)
