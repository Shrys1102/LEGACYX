"""Project-level COBOL dependency graph builder."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import ProgramIR, SourceSpan, StatementIR
from app.parser.schemas import CopybookResolutionReport


class DependencyNode(BaseModel):
    """Node in the project dependency graph."""

    id: str
    label: str
    node_type: Literal[
        "MAIN_PROGRAM",
        "SUBPROGRAM",
        "EXTERNAL_PROGRAM",
        "COPYBOOK",
        "MISSING_COPYBOOK",
        "FILE_RESOURCE",
        "DATABASE_SUBSYSTEM",
        "EXTERNAL_INTERFACE",
    ]
    file_path: str | None = None
    confirmed: bool = True


class DependencyEdge(BaseModel):
    """Typed, source-anchored relationship between two dependency nodes."""

    id: str
    source: str
    target: str
    relationship_type: Literal[
        "CALL",
        "COPY",
        "FILE_IO",
        "DATABASE_REF",
        "EXTERNAL_INTERFACE",
        "MISSING_COPY",
        "CIRCULAR_COPY",
    ]
    confirmed: bool = True
    source_location: SourceSpan | None = None
    detail: str | None = None


class DependencyGraph(BaseModel):
    """Machine-readable & API-ready dependency graph."""

    nodes: list[DependencyNode] = Field(default_factory=list)
    edges: list[DependencyEdge] = Field(default_factory=list)
    internal_dependencies: list[str] = Field(default_factory=list)
    external_dependencies: list[str] = Field(default_factory=list)
    missing_dependencies: list[str] = Field(default_factory=list)
    circular_dependencies: list[list[str]] = Field(default_factory=list)


def build_dependency_graph(
    *,
    programs: list[ProgramIR],
    probable_main_by_file: dict[str, bool],
    copybook_reports: dict[str, CopybookResolutionReport],
) -> DependencyGraph:
    """Construct project-level dependency graph across programs, copybooks, files, and subsystems."""
    nodes: dict[str, DependencyNode] = {}
    edges: list[DependencyEdge] = []
    internal_deps: set[str] = set()
    external_deps: set[str] = set()
    missing_deps: set[str] = set()
    circular_chains: list[list[str]] = []
    edge_counter = 0

    def _add_node(node: DependencyNode) -> None:
        if node.id not in nodes:
            nodes[node.id] = node

    def _add_edge(
        *,
        source: str,
        target: str,
        rel_type: DependencyEdge.__annotations__["relationship_type"],  # type: ignore[valid-type]
        span: SourceSpan | None,
        confirmed: bool = True,
        detail: str | None = None,
    ) -> None:
        nonlocal edge_counter
        edge_counter += 1
        edges.append(
            DependencyEdge(
                id=f"EDGE-{edge_counter:04d}",
                source=source,
                target=target,
                relationship_type=rel_type,
                confirmed=confirmed,
                source_location=span,
                detail=detail,
            )
        )

    program_id_to_node: dict[str, str] = {}
    for prog in programs:
        src_file = prog.metadata.source_filename
        is_main = probable_main_by_file.get(src_file, False)
        node_id = f"PROG:{prog.metadata.program_id}"
        program_id_to_node[prog.metadata.program_id.upper()] = node_id
        _add_node(
            DependencyNode(
                id=node_id,
                label=prog.metadata.program_id,
                node_type="MAIN_PROGRAM" if is_main else "SUBPROGRAM",
                file_path=src_file,
                confirmed=not is_main,  # main vs subprogram role is heuristic
            )
        )

    for prog in programs:
        src_file = prog.metadata.source_filename
        prog_node_id = f"PROG:{prog.metadata.program_id}"

        # 1. COPY relationships
        cb_report = copybook_reports.get(src_file)
        if cb_report:
            for ref in cb_report.references:
                span = SourceSpan(
                    file=ref.referenced_from_file,
                    start_line=ref.referenced_at_line,
                    end_line=ref.referenced_at_line,
                )
                if ref.status == "RESOLVED" and ref.resolved_file:
                    cb_node_id = f"COPY:{ref.resolved_file}"
                    _add_node(
                        DependencyNode(
                            id=cb_node_id,
                            label=ref.copybook_name,
                            node_type="COPYBOOK",
                            file_path=ref.resolved_file,
                            confirmed=True,
                        )
                    )
                    _add_edge(
                        source=f"PROG:{prog.metadata.program_id}" if ref.referenced_from_file == src_file else f"COPY:{ref.referenced_from_file}",
                        target=cb_node_id,
                        rel_type="COPY",
                        span=span,
                        confirmed=True,
                    )
                    internal_deps.add(ref.resolved_file)
                elif ref.status == "MISSING":
                    miss_id = f"MISSING_COPY:{ref.copybook_name}"
                    _add_node(
                        DependencyNode(
                            id=miss_id,
                            label=f"{ref.copybook_name} (MISSING)",
                            node_type="MISSING_COPYBOOK",
                            confirmed=True,
                        )
                    )
                    _add_edge(
                        source=prog_node_id,
                        target=miss_id,
                        rel_type="MISSING_COPY",
                        span=span,
                        confirmed=True,
                        detail=f"Copybook '{ref.copybook_name}' not found.",
                    )
                    missing_deps.add(ref.copybook_name)
                elif ref.status == "CIRCULAR" and ref.resolved_file:
                    cyc_id = f"COPY:{ref.resolved_file}"
                    _add_node(
                        DependencyNode(
                            id=cyc_id,
                            label=ref.copybook_name,
                            node_type="COPYBOOK",
                            file_path=ref.resolved_file,
                            confirmed=True,
                        )
                    )
                    _add_edge(
                        source=f"COPY:{ref.referenced_from_file}" if ref.referenced_from_file != src_file else prog_node_id,
                        target=cyc_id,
                        rel_type="CIRCULAR_COPY",
                        span=span,
                        confirmed=True,
                        detail=" -> ".join(ref.cycle_path),
                    )
                    circular_chains.append(ref.cycle_path)

        # 2. File descriptors
        for fd in prog.files:
            file_node_id = f"FILE:{fd.logical_name}"
            _add_node(
                DependencyNode(
                    id=file_node_id,
                    label=f"{fd.logical_name}" + (f" ({fd.assign_to})" if fd.assign_to else ""),
                    node_type="FILE_RESOURCE",
                    confirmed=True,
                )
            )
            _add_edge(
                source=prog_node_id,
                target=file_node_id,
                rel_type="FILE_IO",
                span=fd.source_span,
                confirmed=True,
                detail=f"organization={fd.organization or 'SEQUENTIAL'}",
            )
            external_deps.add(f"FILE:{fd.logical_name}")

        # 3. Procedure CALLs, EXEC SQL / DLI, EXEC CICS
        def _inspect_stmt(stmt: StatementIR) -> None:
            if stmt.statement_type == "CALL" and stmt.call_target:
                callee = stmt.call_target.upper()
                if callee in program_id_to_node:
                    target_id = program_id_to_node[callee]
                    internal_deps.add(callee)
                else:
                    target_id = f"EXT_PROG:{callee}"
                    _add_node(
                        DependencyNode(
                            id=target_id,
                            label=f"{callee} (External)",
                            node_type="EXTERNAL_PROGRAM",
                            confirmed=True,
                        )
                    )
                    external_deps.add(f"CALL:{callee}")
                _add_edge(
                    source=prog_node_id,
                    target=target_id,
                    rel_type="CALL",
                    span=stmt.source_span,
                    confirmed=True,
                )
            elif stmt.statement_type in ("EXEC_SQL", "EXEC_DLI"):
                db_id = f"SUBSYS:{stmt.statement_type}"
                _add_node(
                    DependencyNode(
                        id=db_id,
                        label="Embedded SQL / IMS DB",
                        node_type="DATABASE_SUBSYSTEM",
                        confirmed=True,
                    )
                )
                _add_edge(
                    source=prog_node_id,
                    target=db_id,
                    rel_type="DATABASE_REF",
                    span=stmt.source_span,
                    confirmed=True,
                )
                external_deps.add(stmt.verb)
            elif stmt.statement_type == "EXEC_CICS":
                cics_id = "SUBSYS:EXEC_CICS"
                _add_node(
                    DependencyNode(
                        id=cics_id,
                        label="CICS Transaction Interface",
                        node_type="EXTERNAL_INTERFACE",
                        confirmed=True,
                    )
                )
                _add_edge(
                    source=prog_node_id,
                    target=cics_id,
                    rel_type="EXTERNAL_INTERFACE",
                    span=stmt.source_span,
                    confirmed=True,
                )
                external_deps.add("EXEC CICS")

            for child in stmt.children:
                _inspect_stmt(child)

        for para in prog.paragraphs:
            for s in para.statements:
                _inspect_stmt(s)

    return DependencyGraph(
        nodes=list(nodes.values()),
        edges=edges,
        internal_dependencies=sorted(internal_deps),
        external_dependencies=sorted(external_deps),
        missing_dependencies=sorted(missing_deps),
        circular_dependencies=circular_chains,
    )
