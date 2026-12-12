"""Hybrid Business Rule Extraction Orchestrator (Layer A -> Layer B -> Layer C -> Graph)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from app.agents.llm_provider import LLMProvider, NoOpLLMProvider
from app.analyzer.ir_schemas import ProgramIR
from app.analyzer.orchestrator import ProjectAnalysisBundle
from app.business_rules.ai_interpreter import interpret_rules_with_ai
from app.business_rules.dependency_graph import build_rule_dependency_graph
from app.business_rules.deterministic_extractor import DeterministicRuleExtractor
from app.business_rules.schemas import (
    BusinessRuleSchema,
    ExtractionDiagnostic,
    ExtractionMethod,
    RuleDependencyGraph,
)
from app.business_rules.validator import validate_extracted_rules


@dataclass
class RuleExtractionBundle:
    """Complete output of deterministic + optional AI rule extraction."""

    rules: list[BusinessRuleSchema] = field(default_factory=list)
    dependency_graph: RuleDependencyGraph = field(default_factory=RuleDependencyGraph)
    diagnostics: list[ExtractionDiagnostic] = field(default_factory=list)
    extraction_method: ExtractionMethod = ExtractionMethod.DETERMINISTIC_IR
    llm_provider: str | None = None
    llm_model: str | None = None


def run_rule_extraction(
    *,
    project_id: uuid.UUID,
    analysis_bundle: ProjectAnalysisBundle,
    source_texts_by_file: dict[str, str],
    source_hashes: dict[str, str],
    llm_provider: LLMProvider | None = None,
    enable_ai_interpretation: bool = True,
    max_rules_for_ai: int = 30,
) -> RuleExtractionBundle:
    """Execute Layer A deterministic extraction, optional Layer B AI enrichment, Layer C validation, and graph build."""
    extractor = DeterministicRuleExtractor()
    sem_by_file = {s.source_filename: s for s in analysis_bundle.semantic_analyses}
    irs_by_id: dict[str, ProgramIR] = {}

    all_rules: list[BusinessRuleSchema] = []
    all_diagnostics: list[ExtractionDiagnostic] = []

    for prog_ir in analysis_bundle.program_irs:
        irs_by_id[prog_ir.metadata.program_id] = prog_ir
        sem = sem_by_file.get(prog_ir.metadata.source_filename)
        if sem is None:
            continue
        det_res = extractor.extract_for_program(
            project_id=project_id,
            program_ir=prog_ir,
            semantic=sem,
            source_hashes=source_hashes,
        )
        all_rules.extend(det_res.rules)
        all_diagnostics.extend(det_res.diagnostics)

    provider = llm_provider or NoOpLLMProvider()
    used_ai = False
    if enable_ai_interpretation:
        all_rules, ai_diags = interpret_rules_with_ai(
            rules=all_rules,
            program_irs_by_id=irs_by_id,
            source_texts_by_file=source_texts_by_file,
            provider=provider,
            max_rules=max_rules_for_ai,
        )
        all_diagnostics.extend(ai_diags)
        used_ai = provider.is_available() and any(r.ai_interpretation is not None for r in all_rules)

    all_rules, val_diags = validate_extracted_rules(rules=all_rules, program_irs_by_id=irs_by_id)
    all_diagnostics.extend(val_diags)

    graph = build_rule_dependency_graph(all_rules)

    return RuleExtractionBundle(
        rules=all_rules,
        dependency_graph=graph,
        diagnostics=all_diagnostics,
        extraction_method=ExtractionMethod.HYBRID_AI if used_ai else ExtractionMethod.DETERMINISTIC_IR,
        llm_provider=provider.provider_name if provider.is_available() else None,
        llm_model=provider.model_name if provider.is_available() else None,
    )
