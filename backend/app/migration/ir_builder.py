"""Transforms M2 ProgramIR + M3 BusinessRules + DependencyGraph into MigrationIR."""

from __future__ import annotations

import re

from app.analyzer.ir_schemas import DataItemIR, ProgramIR, StatementIR
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.business_rules.schemas import BusinessRuleSchema
from app.migration.ir import (
    MIGRATION_IR_VERSION,
    MigrationDependencyIR,
    MigrationIR,
    MigrationRuleBinding,
    MigrationUnitIR,
    MigrationVariableIR,
)

_NUM_LIT_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?$")


def _parse_value_clause(raw_value: str | None) -> tuple[str, str | None]:
    if not raw_value:
        return "NONE", None
    cleaned = raw_value.strip()
    upper = cleaned.upper()
    for prefix in ("VALUE IS ", "VALUES ARE ", "VALUE ", "VALUES "):
        if upper.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
            upper = cleaned.upper()
            break

    if upper in ("ZERO", "ZEROS", "ZEROES"):
        return "ZERO", "0"
    if upper in ("SPACE", "SPACES"):
        return "SPACE", ""
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        return "STRING", cleaned[1:-1]
    if _NUM_LIT_RE.match(cleaned):
        return "NUMERIC", cleaned
    return "STRING", cleaned


def _convert_data_item(item: DataItemIR) -> MigrationVariableIR:
    init_kind, init_lit = _parse_value_clause(item.value_clause)
    return MigrationVariableIR(
        id=item.id,
        name=item.name,
        level=item.level,
        section=item.section,
        parent_name=item.parent_name,
        is_group=item.is_group,
        pic_raw=item.pic_raw,
        canonical_type=item.canonical_type.value,
        digits=item.digits,
        scale=item.scale,
        length=item.length,
        signed=item.signed,
        usage=item.usage,
        initial_value_kind=init_kind,
        initial_value_literal=init_lit,
        occurs_max=item.occurs_max,
        redefines=item.redefines,
        conditions_88=[c.model_dump(mode="json") for c in item.conditions_88],
        source_span=item.source_span,
    )


def build_migration_ir(
    *,
    project_id: str,
    analysis_bundle: ProjectAnalysisBundle,
    rules: list[BusinessRuleSchema],
) -> MigrationIR:
    """Build language-neutral MigrationIR linking M2 IR and M3 BusinessRules."""
    sem_by_file = {s.source_filename: s for s in analysis_bundle.semantic_analyses}
    rules_by_prog: dict[str, list[BusinessRuleSchema]] = {}
    for r in rules:
        rules_by_prog.setdefault(r.program_id, []).append(r)

    units: list[MigrationUnitIR] = []
    for prog_ir in analysis_bundle.program_irs:
        pid = prog_ir.metadata.program_id
        sem = sem_by_file.get(prog_ir.metadata.source_filename)

        prog_rules = [
            MigrationRuleBinding(
                rule_id=str(r.rule_id),
                rule_code=r.rule_code,
                rule_name=r.rule_name,
                rule_category=r.rule_category.value,
                ir_node_ids=[ev.ir_node_id for ev in r.evidence],
                source_references=r.source_references,
            )
            for r in rules_by_prog.get(pid, [])
        ]

        # Collect dependencies belonging to this program node
        prog_node_id = f"PROG:{pid}"
        deps: list[MigrationDependencyIR] = []
        for edge in analysis_bundle.dependency_graph.edges:
            if edge.source == prog_node_id:
                deps.append(
                    MigrationDependencyIR(
                        target=edge.target,
                        relationship_type=edge.relationship_type,
                        is_internal=edge.target.startswith(("COPY:", "PROG:")),
                        source_span=edge.source_location,
                    )
                )

        unsupported_list = [
            f.model_dump(mode="json")
            for f in (sem.construct_findings if sem else [])
        ]

        units.append(
            MigrationUnitIR(
                program_id=pid,
                source_filename=prog_ir.metadata.source_filename,
                source_format=prog_ir.metadata.source_format,
                source_sha256=prog_ir.metadata.source_sha256,
                divisions=prog_ir.divisions,
                variables=[_convert_data_item(d) for d in prog_ir.data_items],
                files=prog_ir.files,
                sections=prog_ir.sections,
                paragraphs=prog_ir.paragraphs,
                business_rules=prog_rules,
                dependencies=deps,
                unsupported_constructs=unsupported_list,
                supportability_tier=sem.supportability_tier if sem else "AUTO_MIGRATABLE",
            )
        )

    return MigrationIR(
        migration_ir_version=MIGRATION_IR_VERSION,
        project_id=project_id,
        units=units,
    )
