"""Provider-independent AI + Deterministic Migration Planner."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.agents.llm_provider import LLMProvider, LLMProviderError
from app.dependencies.adapter import DependencyMigrationPlan, analyze_migration_dependencies
from app.migration.ir import MigrationIR, MigrationUnitIR
from app.migration.type_mapper import CobolTypeMapper, TypeMappingRecord


def to_pascal_case(cobol_name: str) -> str:
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", cobol_name) if p]
    if not parts:
        return "LegacyUnit"
    out = "".join(p[:1].upper() + p[1:].lower() for p in parts)
    return f"N{out}" if out[0].isdigit() else out


def to_camel_case(cobol_name: str) -> str:
    pascal = to_pascal_case(cobol_name)
    return pascal[:1].lower() + pascal[1:]


class PlannedMigrationUnit(BaseModel):
    """Planned migration mapping for one COBOL program unit."""

    program_id: str
    source_filename: str
    target_package: str
    target_service_class: str
    target_state_class: str
    target_entrypoint_class: str
    supportability_tier: str
    type_mappings: list[TypeMappingRecord] = Field(default_factory=list)
    business_rule_codes: list[str] = Field(default_factory=list)
    unsupported_constructs: list[dict] = Field(default_factory=list)


class AIPlanRecommendations(BaseModel):
    """Pydantic-validated AI enrichment for a MigrationPlan."""

    transformation_strategy: str = Field(min_length=10, max_length=2000)
    potential_risks: list[str] = Field(default_factory=list, max_length=10)
    human_review_requirements: list[str] = Field(default_factory=list, max_length=10)


class MigrationPlan(BaseModel):
    """Complete structured migration plan produced before code generation."""

    plan_version: str = "1.0.0"
    project_id: str
    base_package: str
    planning_mode: str  # DETERMINISTIC | HYBRID_AI
    llm_provider: str | None = None
    llm_model: str | None = None
    units: list[PlannedMigrationUnit] = Field(default_factory=list)
    shared_copybook_models: list[str] = Field(default_factory=list)
    dependency_plan: DependencyMigrationPlan
    transformation_strategy: str
    potential_risks: list[str] = Field(default_factory=list)
    unsupported_constructs: list[dict] = Field(default_factory=list)
    human_review_requirements: list[str] = Field(default_factory=list)
    validation_requirements: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class MigrationPlanner:
    """Produces a deterministic MigrationPlan optionally enriched by an LLMProvider."""

    def __init__(self, type_mapper: CobolTypeMapper | None = None) -> None:
        self.type_mapper = type_mapper or CobolTypeMapper()

    def build_plan(
        self,
        *,
        migration_ir: MigrationIR,
        base_package: str = "com.legacyx.migrated",
        llm_provider: LLMProvider | None = None,
        enable_ai: bool = True,
    ) -> MigrationPlan:
        dep_plan = analyze_migration_dependencies(migration_ir)
        planned_units: list[PlannedMigrationUnit] = []
        shared_copybooks: set[str] = set()
        all_unsupported: list[dict] = []
        risks: list[str] = list(dep_plan.blockers) + list(dep_plan.warnings)
        review_reqs: list[str] = [
            "Review all generated BigDecimal precision/scale assignments against COBOL PIC clauses.",
            "Explicit human approval is required before generated Java artifacts are marked APPROVED.",
        ]

        for unit in migration_ir.units:
            mappings = [self.type_mapper.map_variable(v) for v in unit.variables]
            for m in mappings:
                risks.extend(m.warnings)
                if not m.is_supported and m.unsupported_reason:
                    all_unsupported.append(
                        {"program_id": unit.program_id, "variable": m.variable_name, "reason": m.unsupported_reason}
                    )

            for dep in unit.dependencies:
                if dep.relationship_type == "COPY" and dep.target.startswith("COPY:"):
                    shared_copybooks.add(dep.target.replace("COPY:", ""))

            all_unsupported.extend(unit.unsupported_constructs)
            if unit.unsupported_constructs:
                review_reqs.append(
                    f"Resolve {len(unit.unsupported_constructs)} flagged/unsupported construct(s) in {unit.program_id}."
                )

            pascal = to_pascal_case(unit.program_id)
            pkg = f"{base_package}.{to_camel_case(unit.program_id).lower()}"
            planned_units.append(
                PlannedMigrationUnit(
                    program_id=unit.program_id,
                    source_filename=unit.source_filename,
                    target_package=pkg,
                    target_service_class=f"{pascal}Service",
                    target_state_class=f"{pascal}State",
                    target_entrypoint_class=f"{pascal}Main",
                    supportability_tier=unit.supportability_tier,
                    type_mappings=mappings,
                    business_rule_codes=[r.rule_code for r in unit.business_rules],
                    unsupported_constructs=unit.unsupported_constructs,
                )
            )

        strategy = (
            "Modular Java 21 migration preserving COBOL paragraphs as cohesive service methods, "
            "DATA DIVISION records as typed state/model classes with BigDecimal fixed-point arithmetic, "
            "and explicit UnsupportedOperationException boundaries for unsupported mainframe subsystems."
        )
        mode = "DETERMINISTIC"
        provider_name: str | None = None
        model_name: str | None = None

        if enable_ai and llm_provider is not None and llm_provider.is_available():
            summary_payload = "\n".join(
                f"- Program {u.program_id}: tier={u.supportability_tier}, vars={len(u.type_mappings)}, "
                f"rules={len(u.business_rule_codes)}, unsupported={len(u.unsupported_constructs)}"
                for u in planned_units
            )
            system_prompt = (
                "You are a Senior Java Architect planning a COBOL-to-Java 21 migration. "
                "Provide concise architectural strategy, risks, and human review items based ONLY "
                "on the supplied verified Migration IR summary. Never remove unsupported construct flags."
            )
            user_prompt = (
                f"Migration Units:\n{summary_payload}\n"
                f"Dependency Blockers: {dep_plan.blockers}\n"
                f"Dependency Warnings: {dep_plan.warnings}\n"
            )
            try:
                ai_res = llm_provider.complete_structured(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    response_model=AIPlanRecommendations,
                    timeout_seconds=20,
                )
                strategy = ai_res.parsed.transformation_strategy
                for r in ai_res.parsed.potential_risks:
                    if r not in risks:
                        risks.append(r)
                for req in ai_res.parsed.human_review_requirements:
                    if req not in review_reqs:
                        review_reqs.append(req)
                mode = "HYBRID_AI"
                provider_name = ai_res.provider
                model_name = ai_res.model
            except LLMProviderError as exc:
                risks.append(f"AI planner enrichment unavailable ({exc}); deterministic plan retained.")

        return MigrationPlan(
            project_id=migration_ir.project_id,
            base_package=base_package,
            planning_mode=mode,
            llm_provider=provider_name,
            llm_model=model_name,
            units=planned_units,
            shared_copybook_models=sorted(shared_copybooks),
            dependency_plan=dep_plan,
            transformation_strategy=strategy,
            potential_risks=list(dict.fromkeys(risks)),
            unsupported_constructs=all_unsupported,
            human_review_requirements=list(dict.fromkeys(review_reqs)),
            validation_requirements=[
                "Static Java syntax & forbidden-API validation (GeneratedCodeValidator)",
                "Isolated Docker Maven compilation (legacyx-java-runner, --network=none)",
                "JUnit 5 smoke execution & differential equivalence verification (Milestone M5)",
            ],
            warnings=list(dict.fromkeys(dep_plan.warnings)),
        )
