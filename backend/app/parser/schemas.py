"""Parser interface contracts, diagnostics, and copybook resolution models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import ProgramIR


class SourceLocation(BaseModel):
    """Exact file, line, and column coordinates for diagnostics and AST nodes."""

    file: str
    line: int = Field(ge=1)
    column: int | None = Field(default=None, ge=0)
    end_line: int | None = Field(default=None, ge=1)
    end_column: int | None = Field(default=None, ge=0)


class ParserDiagnostic(BaseModel):
    """Structured diagnostic emitted during preprocessing, copybook resolution, or parsing."""

    severity: Literal["ERROR", "WARNING", "INFO"]
    code: str
    message: str
    location: SourceLocation
    offending_token: str | None = None
    phase: Literal["PREPROCESSOR", "COPYBOOK", "LEXER", "PARSER", "SEMANTIC"] = "PARSER"


class CopybookReplacingRule(BaseModel):
    """Recorded COPY ... REPLACING substitution pair."""

    target: str
    replacement: str


class CopybookReference(BaseModel):
    """Single COPY directive resolved or flagged during preprocessing."""

    copybook_name: str
    library_name: str | None = None
    referenced_from_file: str
    referenced_at_line: int
    resolved_file: str | None = None
    status: Literal["RESOLVED", "MISSING", "CIRCULAR"]
    replacing_rules: list[CopybookReplacingRule] = Field(default_factory=list)
    cycle_path: list[str] = Field(default_factory=list)


class CopybookResolutionReport(BaseModel):
    """Project- or program-level copybook resolution report."""

    references: list[CopybookReference] = Field(default_factory=list)
    missing_copybooks: list[str] = Field(default_factory=list)
    circular_chains: list[list[str]] = Field(default_factory=list)
    diagnostics: list[ParserDiagnostic] = Field(default_factory=list)


@dataclass(frozen=True)
class LineOrigin:
    """Maps an expanded buffer line back to its immutable source file and line."""

    file: str
    line: int
    original_text: str


@dataclass
class PreprocessedUnit:
    """Result of copybook expansion before ANTLR4 parsing."""

    entry_file: str
    expanded_source: str
    origin_by_line: dict[int, LineOrigin] = field(default_factory=dict)
    copybook_report: CopybookResolutionReport = field(default_factory=CopybookResolutionReport)


class ParserResult(BaseModel):
    """Standardized output contract returned by any CobolParserAdapter."""

    parser_name: str
    parser_version: str
    success: bool
    program_ir: ProgramIR | None = None
    diagnostics: list[ParserDiagnostic] = Field(default_factory=list)
    parse_duration_ms: int = 0
