"""Extended M6 Dependency Discovery across Copybooks, Files, VSAM, DB2/SQL, CICS, CALLs, and JCL."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import ProgramIR, SourceSpan
from app.analyzer.orchestrator import ProjectAnalysisBundle

DependencyCategory = Literal[
    "COPYBOOK",
    "SEQUENTIAL_FILE",
    "INDEXED_FILE_VSAM",
    "RELATIVE_FILE",
    "DB2_SQL",
    "CICS",
    "INTERNAL_CALL",
    "EXTERNAL_CALL",
    "JCL_REFERENCE",
    "MAINFRAME_SYSTEM",
]

ModernizationGroup = Literal[
    "AUTOMATICALLY_MIGRATED",
    "PARTIALLY_MIGRATED",
    "REQUIRES_HUMAN_REVIEW",
    "UNSUPPORTED",
    "NOT_APPLICABLE",
]

RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class DiscoveredDependencyItem(BaseModel):
    """Comprehensive dependency inventory record anchored to COBOL source lines."""

    dependency_id: str
    name: str
    category: DependencyCategory
    related_program: str
    original_location: SourceSpan | None = None
    usage_pattern: str
    required_inputs: list[str] = Field(default_factory=list)
    required_outputs: list[str] = Field(default_factory=list)
    migration_feasibility: Literal["AUTOMATED", "PARTIAL", "MANUAL_REVIEW", "UNSUPPORTED"]
    modernization_group: ModernizationGroup
    risk_level: RiskLevel
    unsupported_behavior: str | None = None
    recommended_modernization_target: str
    raw_snippets: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


_JCL_REF_RE = re.compile(r"\b(?:DDNAME|PGM=|STEPLIB|SYSIN|SYSOUT)\b", re.IGNORECASE)
_VSAM_ORG_RE = re.compile(r"ORGANIZATION\s+IS\s+(INDEXED|RELATIVE|LINE\s+SEQUENTIAL|SEQUENTIAL)", re.IGNORECASE)
_RECORD_KEY_RE = re.compile(r"(?:ALTERNATE\s+)?RECORD\s+KEY\s+IS\s+([A-Z0-9-]+)", re.IGNORECASE)
_SQL_BLOCK_RE = re.compile(r"EXEC\s+SQL(.*?)END-EXEC", re.IGNORECASE | re.DOTALL)
_CICS_BLOCK_RE = re.compile(r"EXEC\s+CICS(.*?)END-EXEC", re.IGNORECASE | re.DOTALL)


def _walk_statements(prog: ProgramIR):
    for para in prog.paragraphs:
        stack = list(para.statements)
        while stack:
            st = stack.pop(0)
            yield st
            for br in st.branches:
                stack.extend(br.statements)
            stack.extend(st.children)


def discover_project_dependencies(
    *,
    analysis_bundle: ProjectAnalysisBundle,
    source_texts_by_file: dict[str, str] | None = None,
) -> list[DiscoveredDependencyItem]:
    """Perform deep dependency discovery combining M2 IR, copybooks, files, SQL/CICS blocks, and JCL hints."""
    texts = source_texts_by_file or {}
    items: list[DiscoveredDependencyItem] = []
    seq = 0

    def _next_id() -> str:
        nonlocal seq
        seq += 1
        return f"DEP-{seq:04d}"

    known_programs = {p.metadata.program_id.upper() for p in analysis_bundle.program_irs}

    for prog in analysis_bundle.program_irs:
        prog_id = prog.metadata.program_id
        src_file = prog.metadata.source_filename
        raw_text = texts.get(src_file, "")

        # 1. COPYBOOKS (resolved & missing)
        cb_report = analysis_bundle.copybook_reports.get(src_file)
        if cb_report:
            seen_cb: set[tuple[str, str]] = set()
            for ref in cb_report.references:
                key = (ref.copybook_name.upper(), ref.status)
                if key in seen_cb:
                    continue
                seen_cb.add(key)
                span = SourceSpan(
                    file=ref.referenced_from_file,
                    start_line=ref.referenced_at_line,
                    end_line=ref.referenced_at_line,
                )
                is_resolved = ref.status == "RESOLVED"
                items.append(
                    DiscoveredDependencyItem(
                        dependency_id=_next_id(),
                        name=ref.resolved_file or ref.copybook_name,
                        category="COPYBOOK",
                        related_program=prog_id,
                        original_location=span,
                        usage_pattern=f"COPY {ref.copybook_name} ({ref.status})",
                        required_inputs=["Copybook data definitions"],
                        required_outputs=["Java typed record POJO class"],
                        migration_feasibility="AUTOMATED" if is_resolved else "UNSUPPORTED",
                        modernization_group="AUTOMATICALLY_MIGRATED" if is_resolved else "UNSUPPORTED",
                        risk_level="LOW" if is_resolved else "CRITICAL",
                        unsupported_behavior=None if is_resolved else f"Copybook '{ref.copybook_name}' is missing or circular.",
                        recommended_modernization_target="Generate immutable/typed Java record model class preserving PIC scale & ordering.",
                        metadata={"copybook_name": ref.copybook_name, "resolved_file": ref.resolved_file, "status": ref.status},
                    )
                )

        # 2. FILE DESCRIPTORS & VSAM / SEQUENTIAL / RELATIVE CLASSIFICATION
        stmts = list(_walk_statements(prog))
        for fdesc in prog.files:
            org = (fdesc.organization or "SEQUENTIAL").upper()
            raw_org_match = _VSAM_ORG_RE.search(raw_text)
            if org == "SEQUENTIAL" and raw_org_match and fdesc.logical_name.upper() in raw_text.upper():
                # Keep specific organization if matched near SELECT
                sel_pat = re.search(
                    rf"SELECT\s+{re.escape(fdesc.logical_name)}\b.*?(?=\.\s*\n)",
                    raw_text,
                    re.IGNORECASE | re.DOTALL,
                )
                if sel_pat:
                    m_org = _VSAM_ORG_RE.search(sel_pat.group(0))
                    if m_org:
                        org = m_org.group(1).upper()

            io_verbs = sorted(
                {
                    st.verb.upper()
                    for st in stmts
                    if st.statement_type in ("OPEN", "CLOSE", "READ", "WRITE", "REWRITE", "DELETE", "START")
                }
            )
            if "INDEXED" in org:
                cat: DependencyCategory = "INDEXED_FILE_VSAM"
                keys = _RECORD_KEY_RE.findall(raw_text)
                items.append(
                    DiscoveredDependencyItem(
                        dependency_id=_next_id(),
                        name=fdesc.assign_to or fdesc.logical_name,
                        category=cat,
                        related_program=prog_id,
                        original_location=fdesc.source_span,
                        usage_pattern=f"VSAM KSDS ({org}, verbs={','.join(io_verbs) or 'SELECT'})",
                        required_inputs=[f"Record key(s): {', '.join(keys) or 'PRIMARY KEY'}"],
                        required_outputs=["Keyed record persistence abstraction (VsamKeyStore)"],
                        migration_feasibility="MANUAL_REVIEW",
                        modernization_group="REQUIRES_HUMAN_REVIEW",
                        risk_level="HIGH",
                        unsupported_behavior="Keyed VSAM KSDS indexing, alternate indexes, and dynamic START/REWRITE semantics require explicit DB/repository mapping.",
                        recommended_modernization_target="Map to PostgreSQL indexed table / Spring Data repository + VsamKeyStore interface.",
                        metadata={"select_name": fdesc.logical_name, "organization": org, "keys": keys, "file_status": fdesc.file_status_var},
                    )
                )
            elif "RELATIVE" in org:
                items.append(
                    DiscoveredDependencyItem(
                        dependency_id=_next_id(),
                        name=fdesc.assign_to or fdesc.logical_name,
                        category="RELATIVE_FILE",
                        related_program=prog_id,
                        original_location=fdesc.source_span,
                        usage_pattern=f"Relative file RRN ({org})",
                        required_inputs=["Relative record number (RRN)"],
                        required_outputs=["Indexed storage abstraction"],
                        migration_feasibility="MANUAL_REVIEW",
                        modernization_group="REQUIRES_HUMAN_REVIEW",
                        risk_level="HIGH",
                        unsupported_behavior="Relative record slot addressing requires explicit random-access store.",
                        recommended_modernization_target="Replace RRN slot access with relational surrogate key or key-value store adapter.",
                        metadata={"select_name": fdesc.logical_name, "organization": org},
                    )
                )
            else:
                fd_fields = [d.name for d in prog.data_items if d.section == "FILE" and not d.is_group and d.level != 88]
                items.append(
                    DiscoveredDependencyItem(
                        dependency_id=_next_id(),
                        name=fdesc.assign_to or fdesc.logical_name,
                        category="SEQUENTIAL_FILE",
                        related_program=prog_id,
                        original_location=fdesc.source_span,
                        usage_pattern=f"Sequential file ({org}, verbs={','.join(io_verbs) or 'FD'})",
                        required_inputs=fd_fields[:8] or ["Sequential record stream"],
                        required_outputs=["Java NIO SequentialRecordFileAdapter + FileStatus ('00'/'10')"],
                        migration_feasibility="PARTIAL",
                        modernization_group="PARTIALLY_MIGRATED",
                        risk_level="MEDIUM",
                        unsupported_behavior="Physical mainframe dataset DD bindings and binary RECFM layouts require runtime path configuration.",
                        recommended_modernization_target="Use generated Java NIO SequentialFilePort preserving fixed-width record ordering and AT END semantics.",
                        metadata={
                            "select_name": fdesc.logical_name,
                            "assign_to": fdesc.assign_to,
                            "organization": org,
                            "file_status_var": fdesc.file_status_var,
                            "record_fields": fd_fields,
                        },
                    )
                )

        # 3. EMBEDDED SQL / DB2
        sql_stmts = [st for st in stmts if st.statement_type == "EXEC_SQL"]
        sql_blocks = [m.strip() for m in _SQL_BLOCK_RE.findall(raw_text)]
        if sql_stmts or sql_blocks:
            joined_sql = " ; ".join(sql_blocks[:4]) or "EXEC SQL"
            has_cursor = "CURSOR" in joined_sql.upper()
            items.append(
                DiscoveredDependencyItem(
                    dependency_id=_next_id(),
                    name=f"{prog_id}:DB2_EXEC_SQL",
                    category="DB2_SQL",
                    related_program=prog_id,
                    original_location=sql_stmts[0].source_span if sql_stmts else None,
                    usage_pattern="Embedded DB2 SQL" + (" (with CURSOR)" if has_cursor else ""),
                    required_inputs=["Host variables (:WS-...) bound from WORKING-STORAGE"],
                    required_outputs=["Generated Java JDBC/Repository interface & transaction boundary plan"],
                    migration_feasibility="PARTIAL",
                    modernization_group="REQUIRES_HUMAN_REVIEW",
                    risk_level="HIGH",
                    unsupported_behavior="DB2 SQLCA, WHENEVER, cursor holdability, and commit scopes cannot execute without target PostgreSQL schema & manual transaction review.",
                    recommended_modernization_target="Extracted Java repository interface backed by PostgreSQL JDBC / Spring Data JPA.",
                    raw_snippets=sql_blocks[:6],
                    metadata={"has_cursor": has_cursor, "statement_count": len(sql_stmts)},
                )
            )

        # 4. EXEC CICS / TRANSACTION INTERFACE
        cics_stmts = [st for st in stmts if st.statement_type == "EXEC_CICS"]
        cics_blocks = [m.strip() for m in _CICS_BLOCK_RE.findall(raw_text)]
        if cics_stmts or cics_blocks:
            items.append(
                DiscoveredDependencyItem(
                    dependency_id=_next_id(),
                    name=f"{prog_id}:CICS_ONLINE",
                    category="CICS",
                    related_program=prog_id,
                    original_location=cics_stmts[0].source_span if cics_stmts else None,
                    usage_pattern="Mainframe CICS BMS / Online Transaction Commands",
                    required_inputs=["COMMAREA / BMS Mapset fields"],
                    required_outputs=["Service boundary architecture & REST/DTO gateway interface"],
                    migration_feasibility="UNSUPPORTED",
                    modernization_group="UNSUPPORTED",
                    risk_level="CRITICAL",
                    unsupported_behavior="CICS runtime pseudo-conversational state, BMS terminal maps, and SYNCPOINT cannot be drop-in translated to batch Java.",
                    recommended_modernization_target="Redesign around stateless REST controller + generated CicsGateway interface.",
                    raw_snippets=cics_blocks[:6],
                    metadata={"statement_count": len(cics_stmts)},
                )
            )

        # 5. CALL STATEMENTS (INTERNAL vs EXTERNAL)
        for st in stmts:
            if st.statement_type == "CALL" and st.targets:
                callee = st.targets[0].strip("'\"")
                is_internal = callee.upper() in known_programs
                items.append(
                    DiscoveredDependencyItem(
                        dependency_id=_next_id(),
                        name=callee,
                        category="INTERNAL_CALL" if is_internal else "EXTERNAL_CALL",
                        related_program=prog_id,
                        original_location=st.source_span,
                        usage_pattern=f"COBOL CALL '{callee}'",
                        required_inputs=[op.raw_text for op in st.expressions[:6]],
                        required_outputs=["Service invocation / Java interface stub"],
                        migration_feasibility="AUTOMATED" if is_internal else "MANUAL_REVIEW",
                        modernization_group="PARTIALLY_MIGRATED" if is_internal else "REQUIRES_HUMAN_REVIEW",
                        risk_level="LOW" if is_internal else "HIGH",
                        unsupported_behavior=None if is_internal else f"External binary/module '{callee}' is absent from uploaded corpus.",
                        recommended_modernization_target=(
                            f"Direct Spring/Java service invocation to migrated {callee}Service."
                            if is_internal
                            else f"Generate ExternalProgramPort interface for '{callee}' and bind implementation."
                        ),
                    )
                )

        # 6. JCL / MAINFRAME SYSTEM REFERENCES IN COMMENTS/TEXT
        jcl_hits = _JCL_REF_RE.findall(raw_text)
        if jcl_hits:
            items.append(
                DiscoveredDependencyItem(
                    dependency_id=_next_id(),
                    name=f"{prog_id}:JCL_REFS",
                    category="JCL_REFERENCE",
                    related_program=prog_id,
                    original_location=SourceSpan(file=src_file, start_line=1, end_line=1),
                    usage_pattern=f"JCL environment tokens detected ({', '.join(sorted(set(jcl_hits)))})",
                    required_inputs=["Mainframe JCL step / DDNAME mappings"],
                    required_outputs=["Container CLI args / environment variables"],
                    migration_feasibility="MANUAL_REVIEW",
                    modernization_group="NOT_APPLICABLE",
                    risk_level="LOW",
                    unsupported_behavior="JCL orchestration runs outside COBOL runtime; replace with Docker entrypoint or batch scheduler.",
                    recommended_modernization_target="Configure explicit environment variables / Kubernetes CronJob / Spring Batch.",
                )
            )

    return items
