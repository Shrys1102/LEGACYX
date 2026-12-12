"""End-to-end COBOL Intelligence Engine orchestrator for a project workspace."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.analyzer.dependency_graph import DependencyGraph, build_dependency_graph
from app.analyzer.ir_schemas import ProgramIR
from app.analyzer.report_builder import StaticAnalysisReport, build_static_analysis_report
from app.analyzer.semantic_analyzer import ProgramSemanticAnalysis, analyze_program_semantics
from app.ingestion.format_detector import SourceFormat, compute_line_metrics, detect_cobol_format
from app.parser.base import CobolParserAdapter
from app.parser.cobol_py_adapter import CobolPyParserAdapter
from app.parser.copybook_resolver import resolve_and_expand_copybooks
from app.parser.schemas import CopybookResolutionReport, ParserDiagnostic


@dataclass(frozen=True)
class ProjectSourceInput:
    """Immutable source input passed into the analysis orchestrator."""

    relative_path: str
    classification: str  # PROGRAM | COPYBOOK
    is_probable_main_program: bool
    source_format: SourceFormat
    sha256: str
    content: str


class ProjectAnalysisBundle(BaseModel):
    """Complete deterministic analysis output persisted for a project."""

    parser_name: str
    parser_version: str
    program_irs: list[ProgramIR] = Field(default_factory=list)
    semantic_analyses: list[ProgramSemanticAnalysis] = Field(default_factory=list)
    copybook_reports: dict[str, CopybookResolutionReport] = Field(default_factory=dict)
    dependency_graph: DependencyGraph
    diagnostics: list[ParserDiagnostic] = Field(default_factory=list)
    report: StaticAnalysisReport


def analyze_cobol_project(
    *,
    sources: list[ProjectSourceInput],
    parser_adapter: CobolParserAdapter | None = None,
    copybook_dirs: list[str] | None = None,
    parse_timeout_seconds: int = 30,
) -> ProjectAnalysisBundle:
    """Run copybook resolution, parsing, IR extraction, semantic analysis, and dependency discovery."""
    adapter = parser_adapter or CobolPyParserAdapter()
    files_by_relpath = {src.relative_path: src.content for src in sources}

    program_irs: list[ProgramIR] = []
    semantic_list: list[ProgramSemanticAnalysis] = []
    copybook_reports: dict[str, CopybookResolutionReport] = {}
    all_diagnostics: list[ParserDiagnostic] = []
    probable_main_by_file: dict[str, bool] = {}
    probable_mains: list[str] = []

    line_totals = {"total_lines": 0, "code_lines": 0, "comment_lines": 0, "blank_lines": 0}
    programs_count = 0
    copybooks_count = 0

    for src in sorted(sources, key=lambda s: s.relative_path):
        fmt = src.source_format or detect_cobol_format(src.content, "auto").source_format
        metrics = compute_line_metrics(src.content, fmt)
        line_totals["total_lines"] += metrics.total_lines
        line_totals["code_lines"] += metrics.code_lines
        line_totals["comment_lines"] += metrics.comment_lines
        line_totals["blank_lines"] += metrics.blank_lines

        if src.classification == "COPYBOOK":
            copybooks_count += 1
            continue

        programs_count += 1
        probable_main_by_file[src.relative_path] = src.is_probable_main_program
        if src.is_probable_main_program:
            probable_mains.append(src.relative_path)

        pp_unit = resolve_and_expand_copybooks(
            entry_file=src.relative_path,
            files_by_relpath=files_by_relpath,
            source_format=fmt,
            copybook_dirs=copybook_dirs,
        )
        copybook_reports[src.relative_path] = pp_unit.copybook_report
        all_diagnostics.extend(pp_unit.copybook_report.diagnostics)

        parse_result = adapter.parse(
            source_text=pp_unit.expanded_source,
            entry_filename=src.relative_path,
            source_format=fmt,
            source_sha256=src.sha256,
            origin_by_line=pp_unit.origin_by_line,
            timeout_seconds=parse_timeout_seconds,
        )
        all_diagnostics.extend(parse_result.diagnostics)

        if parse_result.program_ir is not None:
            prog_ir = parse_result.program_ir
            prog_ir.copy_references = [
                ref.model_dump() for ref in pp_unit.copybook_report.references
            ]
            program_irs.append(prog_ir)
            prog_errors = sum(
                1 for d in [*pp_unit.copybook_report.diagnostics, *parse_result.diagnostics] if d.severity == "ERROR"
            )
            semantic_list.append(analyze_program_semantics(prog_ir, parser_error_count=prog_errors))

    dep_graph = build_dependency_graph(
        programs=program_irs,
        probable_main_by_file=probable_main_by_file,
        copybook_reports=copybook_reports,
    )

    report = build_static_analysis_report(
        total_files=len(sources),
        programs_count=programs_count,
        copybooks_count=copybooks_count,
        line_totals=line_totals,
        program_irs=program_irs,
        semantics_list=semantic_list,
        dependency_graph=dep_graph,
        copybook_reports=copybook_reports,
        diagnostics=all_diagnostics,
        probable_main_programs=probable_mains,
    )

    return ProjectAnalysisBundle(
        parser_name=adapter.parser_name,
        parser_version=adapter.parser_version,
        program_irs=program_irs,
        semantic_analyses=semantic_list,
        copybook_reports=copybook_reports,
        dependency_graph=dep_graph,
        diagnostics=all_diagnostics,
        report=report,
    )
