"""Static semantic analyzer over Canonical ProgramIR."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import (
    DataItemIR,
    ProgramIR,
    SourceSpan,
    StatementIR,
    SupportClassification,
)

_SPECIAL_REGISTERS = {
    "RETURN-CODE", "SORT-RETURN", "TALLY", "WHEN-COMPILED", "CURRENT-DATE",
    "DATE", "DAY", "DAY-OF-WEEK", "TIME", "LINAGE-COUNTER", "LENGTH", "ADDRESS",
    "SPACE", "SPACES", "ZERO", "ZEROS", "ZEROES", "HIGH-VALUE", "HIGH-VALUES",
    "LOW-VALUE", "LOW-VALUES", "QUOTE", "QUOTES", "NULL", "NULLS",
}


class VariableReferenceSummary(BaseModel):
    """Variable usage and precision summary."""

    name: str
    level: int
    section: str
    is_group: bool
    pic_raw: str | None = None
    canonical_type: str
    digits: int | None = None
    scale: int | None = None
    signed: bool = False
    usage: str = "DISPLAY"
    read_count: int = 0
    write_count: int = 0
    is_unused: bool = False
    declaration_span: SourceSpan


class UndefinedIdentifierFinding(BaseModel):
    """Identifier referenced in PROCEDURE DIVISION with no matching DATA declaration."""

    identifier: str
    statement_id: str
    source_span: SourceSpan


class ConstructFinding(BaseModel):
    """Construct classified as SUPPORTED, PARTIAL, or UNSUPPORTED."""

    verb: str
    statement_type: str
    classification: SupportClassification
    reason: str
    source_span: SourceSpan


class OperationInventory(BaseModel):
    """Counts of semantic business operations across the program."""

    assignments: int = 0
    arithmetic_ops: int = 0
    conditionals: int = 0
    loops: int = 0
    paragraph_invocations: int = 0
    program_calls: int = 0
    io_operations: int = 0
    string_operations: int = 0
    unsupported_constructs: int = 0
    partial_constructs: int = 0


class ProgramSemanticAnalysis(BaseModel):
    """Semantic analysis output for one parsed COBOL program."""

    program_id: str
    source_filename: str
    supportability_tier: str  # AUTO_MIGRATABLE | PARTIAL_STUB_REQUIRED | UNSUPPORTED
    cyclomatic_complexity: int
    variables: list[VariableReferenceSummary] = Field(default_factory=list)
    undefined_identifiers: list[UndefinedIdentifierFinding] = Field(default_factory=list)
    unused_variables: list[str] = Field(default_factory=list)
    construct_findings: list[ConstructFinding] = Field(default_factory=list)
    inventory: OperationInventory = Field(default_factory=OperationInventory)


def analyze_program_semantics(
    program_ir: ProgramIR,
    *,
    parser_error_count: int = 0,
) -> ProgramSemanticAnalysis:
    """Perform static semantic analysis over a ProgramIR without guessing."""
    declared_by_name: dict[str, DataItemIR] = {}
    condition_88_names: set[str] = set()
    group_children: dict[str, list[str]] = {}

    for item in program_ir.data_items:
        if item.name != "FILLER":
            declared_by_name[item.name] = item
        if item.parent_name:
            group_children.setdefault(item.parent_name, []).append(item.name)
        for c88 in item.conditions_88:
            condition_88_names.add(c88.name)

    known_symbols: set[str] = set(declared_by_name.keys()) | condition_88_names | _SPECIAL_REGISTERS
    known_symbols |= {f.logical_name for f in program_ir.files}
    known_symbols |= {p.name for p in program_ir.paragraphs}
    known_symbols |= {s.name for s in program_ir.sections}

    read_counts: dict[str, int] = {}
    write_counts: dict[str, int] = {}
    undefined_findings: list[UndefinedIdentifierFinding] = []
    construct_findings: list[ConstructFinding] = []
    inventory = OperationInventory()
    complexity = 1

    def _walk_stmt(stmt: StatementIR) -> None:
        nonlocal complexity

        st_type = stmt.statement_type
        if st_type in ("MOVE", "INITIALIZE", "SET"):
            inventory.assignments += 1
        elif st_type in ("COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
            inventory.arithmetic_ops += 1
        elif st_type in ("IF", "EVALUATE", "SEARCH"):
            inventory.conditionals += 1
            complexity += 1
        elif st_type == "PERFORM":
            if stmt.loop_spec is not None:
                inventory.loops += 1
                complexity += 1
            if stmt.perform_targets:
                inventory.paragraph_invocations += len(stmt.perform_targets)
        elif st_type == "CALL":
            inventory.program_calls += 1
        elif st_type in ("OPEN", "READ", "WRITE", "REWRITE", "CLOSE", "ACCEPT", "DISPLAY"):
            inventory.io_operations += 1
        elif st_type in ("STRING", "UNSTRING", "INSPECT"):
            inventory.string_operations += 1

        if stmt.support_status == SupportClassification.UNSUPPORTED:
            inventory.unsupported_constructs += 1
            construct_findings.append(
                ConstructFinding(
                    verb=stmt.verb,
                    statement_type=st_type,
                    classification=SupportClassification.UNSUPPORTED,
                    reason=stmt.support_note or f"{stmt.verb} is unsupported.",
                    source_span=stmt.source_span,
                )
            )
        elif stmt.support_status == SupportClassification.PARTIAL:
            inventory.partial_constructs += 1
            construct_findings.append(
                ConstructFinding(
                    verb=stmt.verb,
                    statement_type=st_type,
                    classification=SupportClassification.PARTIAL,
                    reason=stmt.support_note or f"{stmt.verb} is partially supported.",
                    source_span=stmt.source_span,
                )
            )

        for r in stmt.reads:
            up = r.upper()
            read_counts[up] = read_counts.get(up, 0) + 1
            if up not in known_symbols and not up.isdigit():
                undefined_findings.append(
                    UndefinedIdentifierFinding(
                        identifier=up, statement_id=stmt.id, source_span=stmt.source_span
                    )
                )

        for t in stmt.targets:
            up = t.upper()
            write_counts[up] = write_counts.get(up, 0) + 1
            if up not in known_symbols and not up.isdigit():
                undefined_findings.append(
                    UndefinedIdentifierFinding(
                        identifier=up, statement_id=stmt.id, source_span=stmt.source_span
                    )
                )

        for child in stmt.children:
            _walk_stmt(child)

    for para in program_ir.paragraphs:
        for stmt in para.statements:
            _walk_stmt(stmt)

    # Propagate group-level usage down to children to avoid false "unused" flags on fields read via group
    def _is_used(item: DataItemIR) -> bool:
        if read_counts.get(item.name, 0) > 0 or write_counts.get(item.name, 0) > 0:
            return True
        if any(
            read_counts.get(c88.name, 0) > 0 or write_counts.get(c88.name, 0) > 0
            for c88 in item.conditions_88
        ):
            return True
        if item.parent_name and (
            read_counts.get(item.parent_name, 0) > 0 or write_counts.get(item.parent_name, 0) > 0
        ):
            return True
        for child_name in group_children.get(item.name, []):
            if read_counts.get(child_name, 0) > 0 or write_counts.get(child_name, 0) > 0:
                return True
        return False

    variables: list[VariableReferenceSummary] = []
    unused_vars: list[str] = []

    for item in program_ir.data_items:
        rc = read_counts.get(item.name, 0)
        wc = write_counts.get(item.name, 0)
        unused = (
            item.name != "FILLER"
            and item.section in ("WORKING-STORAGE", "LOCAL-STORAGE")
            and not _is_used(item)
        )
        if unused and item.name not in unused_vars:
            unused_vars.append(item.name)

        variables.append(
            VariableReferenceSummary(
                name=item.name,
                level=item.level,
                section=item.section,
                is_group=item.is_group,
                pic_raw=item.pic_raw,
                canonical_type=item.canonical_type.value,
                digits=item.digits,
                scale=item.scale,
                signed=item.signed,
                usage=item.usage,
                read_count=rc,
                write_count=wc,
                is_unused=unused,
                declaration_span=item.source_span,
            )
        )

    if inventory.unsupported_constructs > 0:
        tier = "UNSUPPORTED"
    elif parser_error_count > 0:
        tier = "SYNTAX_ERROR"
    elif inventory.partial_constructs > 0:
        tier = "PARTIAL_STUB_REQUIRED"
    else:
        tier = "AUTO_MIGRATABLE"

    return ProgramSemanticAnalysis(
        program_id=program_ir.metadata.program_id,
        source_filename=program_ir.metadata.source_filename,
        supportability_tier=tier,
        cyclomatic_complexity=complexity,
        variables=variables,
        undefined_identifiers=undefined_findings,
        unused_variables=unused_vars,
        construct_findings=construct_findings,
        inventory=inventory,
    )
