"""Detailed Static Analysis Report builder distinguishing confirmed facts from inferences."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.analyzer.dependency_graph import DependencyGraph
from app.analyzer.ir_schemas import IR_VERSION, ProgramIR
from app.analyzer.semantic_analyzer import OperationInventory, ProgramSemanticAnalysis
from app.parser.schemas import CopybookResolutionReport, ParserDiagnostic


class ReportOverview(BaseModel):
    files_analyzed: int
    programs_identified: int
    copybooks_identified: int
    total_lines: int
    code_lines: int
    comment_lines: int
    blank_lines: int
    parser_diagnostics_count: int
    error_count: int
    warning_count: int


class ProgramStructureSummary(BaseModel):
    program_id: str
    source_filename: str
    source_format: str
    divisions_present: list[str]
    sections_count: int
    paragraphs_count: int
    variables_count: int
    files_count: int
    supportability_tier: str
    cyclomatic_complexity: int


class CompatibilitySummary(BaseModel):
    overall_tier: str  # AUTO_MIGRATABLE | PARTIAL_STUB_REQUIRED | UNSUPPORTED
    supported_constructs: list[str] = Field(default_factory=list)
    partially_supported_constructs: list[str] = Field(default_factory=list)
    unsupported_constructs: list[str] = Field(default_factory=list)
    migration_risks: list[str] = Field(default_factory=list)


class FactVsInferenceSummary(BaseModel):
    confirmed_facts: list[str] = Field(default_factory=list)
    inferred_findings: list[str] = Field(default_factory=list)


class StaticAnalysisReport(BaseModel):
    """Comprehensive project-level COBOL static analysis report."""

    ir_version: str = IR_VERSION
    overview: ReportOverview
    programs: list[ProgramStructureSummary] = Field(default_factory=list)
    operation_inventory: OperationInventory = Field(default_factory=OperationInventory)
    dependency_summary: dict[str, object] = Field(default_factory=dict)
    compatibility: CompatibilitySummary
    fact_vs_inference: FactVsInferenceSummary


def build_static_analysis_report(
    *,
    total_files: int,
    programs_count: int,
    copybooks_count: int,
    line_totals: dict[str, int],
    program_irs: list[ProgramIR],
    semantics_list: list[ProgramSemanticAnalysis],
    dependency_graph: DependencyGraph,
    copybook_reports: dict[str, CopybookResolutionReport],
    diagnostics: list[ParserDiagnostic],
    probable_main_programs: list[str],
) -> StaticAnalysisReport:
    error_count = sum(1 for d in diagnostics if d.severity == "ERROR")
    warning_count = sum(1 for d in diagnostics if d.severity == "WARNING")

    overview = ReportOverview(
        files_analyzed=total_files,
        programs_identified=programs_count,
        copybooks_identified=copybooks_count,
        total_lines=line_totals.get("total_lines", 0),
        code_lines=line_totals.get("code_lines", 0),
        comment_lines=line_totals.get("comment_lines", 0),
        blank_lines=line_totals.get("blank_lines", 0),
        parser_diagnostics_count=len(diagnostics),
        error_count=error_count,
        warning_count=warning_count,
    )

    sem_by_file = {s.source_filename: s for s in semantics_list}
    prog_summaries: list[ProgramStructureSummary] = []
    agg_inv = OperationInventory()
    supported_verbs: set[str] = set()
    partial_verbs: set[str] = set()
    unsupported_verbs: set[str] = set()

    for prog in program_irs:
        sem = sem_by_file[prog.metadata.source_filename]
        divs = [name for name, div in prog.divisions.items() if div.present]
        prog_summaries.append(
            ProgramStructureSummary(
                program_id=prog.metadata.program_id,
                source_filename=prog.metadata.source_filename,
                source_format=prog.metadata.source_format,
                divisions_present=divs,
                sections_count=len(prog.sections),
                paragraphs_count=len(prog.paragraphs),
                variables_count=len(prog.data_items),
                files_count=len(prog.files),
                supportability_tier=sem.supportability_tier,
                cyclomatic_complexity=sem.cyclomatic_complexity,
            )
        )
        inv = sem.inventory
        agg_inv.assignments += inv.assignments
        agg_inv.arithmetic_ops += inv.arithmetic_ops
        agg_inv.conditionals += inv.conditionals
        agg_inv.loops += inv.loops
        agg_inv.paragraph_invocations += inv.paragraph_invocations
        agg_inv.program_calls += inv.program_calls
        agg_inv.io_operations += inv.io_operations
        agg_inv.string_operations += inv.string_operations
        agg_inv.unsupported_constructs += inv.unsupported_constructs
        agg_inv.partial_constructs += inv.partial_constructs

        for para in prog.paragraphs:
            for st in para.statements:
                if st.support_status.value == "UNSUPPORTED":
                    unsupported_verbs.add(st.verb)
                elif st.support_status.value == "PARTIAL":
                    partial_verbs.add(st.verb)
                else:
                    supported_verbs.add(st.verb)

    risks: list[str] = []
    if error_count > 0:
        risks.append(f"{error_count} syntax/copybook error(s) detected; AST may be incomplete for failing files.")
    if dependency_graph.missing_dependencies:
        risks.append(f"Missing copybooks: {', '.join(dependency_graph.missing_dependencies)}.")
    if dependency_graph.circular_dependencies:
        risks.append(f"{len(dependency_graph.circular_dependencies)} circular copybook dependency chain(s) detected.")
    if unsupported_verbs:
        risks.append(f"Unsupported constructs require manual architectural boundary: {', '.join(sorted(unsupported_verbs))}.")
    if any(item.redefines for prog in program_irs for item in prog.data_items):
        risks.append("DATA DIVISION contains REDEFINES overlays requiring typed memory-view verification.")

    if unsupported_verbs or error_count > 0:
        overall_tier = "UNSUPPORTED" if unsupported_verbs else "PARTIAL_STUB_REQUIRED"
    elif partial_verbs or dependency_graph.missing_dependencies:
        overall_tier = "PARTIAL_STUB_REQUIRED"
    else:
        overall_tier = "AUTO_MIGRATABLE"

    confirmed_facts = [
        f"Parsed {len(program_irs)} COBOL program(s) using deterministic ANTLR4 Cobol.g4 grammar (cobol-py).",
        f"Resolved {sum(len([r for r in rep.references if r.status == 'RESOLVED']) for rep in copybook_reports.values())} COPY directive(s).",
        f"Detected {error_count} parser/copybook error(s) and {len(unsupported_verbs)} unsupported construct type(s).",
    ]
    inferred_findings = [
        f"Heuristic probable main program(s): {', '.join(probable_main_programs) if probable_main_programs else 'None identified'}.",
        "Unused variable list reflects static PROCEDURE DIVISION identifier scans (excluding dynamic CALL/REDEFINES aliasing).",
    ]

    return StaticAnalysisReport(
        overview=overview,
        programs=prog_summaries,
        operation_inventory=agg_inv,
        dependency_summary={
            "internal_dependencies": dependency_graph.internal_dependencies,
            "external_dependencies": dependency_graph.external_dependencies,
            "missing_dependencies": dependency_graph.missing_dependencies,
            "circular_dependencies": dependency_graph.circular_dependencies,
            "copybook_references_count": sum(len(r.references) for r in copybook_reports.values()),
        },
        compatibility=CompatibilitySummary(
            overall_tier=overall_tier,
            supported_constructs=sorted(supported_verbs),
            partially_supported_constructs=sorted(partial_verbs),
            unsupported_constructs=sorted(unsupported_verbs),
            migration_risks=risks,
        ),
        fact_vs_inference=FactVsInferenceSummary(
            confirmed_facts=confirmed_facts,
            inferred_findings=inferred_findings,
        ),
    )
