"""Pydantic schemas for COBOL analysis API responses."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.analyzer.dependency_graph import DependencyGraph
from app.analyzer.ir_schemas import ProgramIR
from app.analyzer.report_builder import StaticAnalysisReport
from app.analyzer.semantic_analyzer import (
    ConstructFinding,
    ProgramSemanticAnalysis,
    UndefinedIdentifierFinding,
    VariableReferenceSummary,
)
from app.parser.schemas import CopybookResolutionReport, ParserDiagnostic


class AnalysisTriggerRequest(BaseModel):
    copybook_dirs: list[str] = Field(default_factory=lambda: ["copybooks", "cpy", "include"])
    parse_timeout_seconds: int = Field(default=30, ge=5, le=120)


class AnalysisOverviewResponse(BaseModel):
    project_id: uuid.UUID
    analysis_id: uuid.UUID
    job_id: uuid.UUID
    status: str
    parser_name: str
    parser_version: str
    ir_version: str
    supportability_tier: str
    created_at: datetime
    report: StaticAnalysisReport


class AnalysisStructureResponse(BaseModel):
    project_id: uuid.UUID
    ir_version: str
    programs: list[ProgramIR] = Field(default_factory=list)


class ProgramVariablesGroup(BaseModel):
    program_id: str
    source_filename: str
    supportability_tier: str
    variables: list[VariableReferenceSummary] = Field(default_factory=list)
    undefined_identifiers: list[UndefinedIdentifierFinding] = Field(default_factory=list)
    unused_variables: list[str] = Field(default_factory=list)


class AnalysisVariablesResponse(BaseModel):
    project_id: uuid.UUID
    programs: list[ProgramVariablesGroup] = Field(default_factory=list)


class AnalysisDependenciesResponse(BaseModel):
    project_id: uuid.UUID
    dependency_graph: DependencyGraph
    copybook_reports: dict[str, CopybookResolutionReport] = Field(default_factory=dict)


class AnalysisDiagnosticsResponse(BaseModel):
    project_id: uuid.UUID
    diagnostics: list[ParserDiagnostic] = Field(default_factory=list)
    construct_findings: list[ConstructFinding] = Field(default_factory=list)
    semantic_analyses: list[ProgramSemanticAnalysis] = Field(default_factory=list)
