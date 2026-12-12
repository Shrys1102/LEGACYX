"""Versioned Pydantic schemas for Business Rule Extraction, Evidence, Validation, and Dependency Graphs."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from app.analyzer.ir_schemas import SourceSpan

RULE_SCHEMA_VERSION = "1.0.0"


class RuleCategory(str, Enum):
    ARITHMETIC = "ARITHMETIC"
    FINANCIAL = "FINANCIAL"
    VALIDATION = "VALIDATION"
    CONDITIONAL = "CONDITIONAL"
    TRANSACTION = "TRANSACTION"
    ELIGIBILITY = "ELIGIBILITY"
    DATA_TRANSFORMATION = "DATA_TRANSFORMATION"
    FILE_PROCESSING = "FILE_PROCESSING"
    CONTROL_FLOW = "CONTROL_FLOW"
    ERROR_HANDLING = "ERROR_HANDLING"
    INTER_PROGRAM_INTERACTION = "INTER_PROGRAM_INTERACTION"


class ExtractionMethod(str, Enum):
    DETERMINISTIC_IR = "DETERMINISTIC_IR"
    HYBRID_AI = "HYBRID_AI"
    INFERRED = "INFERRED"


class RuleValidationStatus(str, Enum):
    EXTRACTED = "EXTRACTED"
    VALIDATED = "VALIDATED"
    INFERRED = "INFERRED"
    AMBIGUOUS = "AMBIGUOUS"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"
    UNSUPPORTED = "UNSUPPORTED"
    REJECTED = "REJECTED"


class RuleVariableRef(BaseModel):
    """Typed variable reference bound to a rule input or output."""

    name: str
    role: Literal["INPUT", "OUTPUT", "CONDITION"]
    data_type: str | None = None
    pic_raw: str | None = None
    digits: int | None = None
    scale: int | None = None
    signed: bool = False
    declared: bool = True
    declaration_span: SourceSpan | None = None


class RuleExpression(BaseModel):
    """Formal expression derived from IR AST nodes."""

    raw_expression: str
    operation_type: str
    normalized_expression: str
    identifiers: list[str] = Field(default_factory=list)
    literals: list[str] = Field(default_factory=list)


class RuleCondition(BaseModel):
    """Structured predicate condition including branch polarity and nesting depth."""

    expression: str
    polarity: Literal["POSITIVE", "NEGATED", "CASE_ARM", "DEFAULT_OTHER", "LOOP_GUARD"] = "POSITIVE"
    nesting_depth: int = 0
    identifiers: list[str] = Field(default_factory=list)
    source_span: SourceSpan | None = None


class RuleBranchOutcome(BaseModel):
    """Branch outcome inside a conditional or EVALUATE rule."""

    branch_label: str
    condition: RuleCondition
    assignments: list[str] = Field(default_factory=list)
    statement_ids: list[str] = Field(default_factory=list)
    source_span: SourceSpan


class RuleEvidence(BaseModel):
    """Immutable deterministic evidence anchoring a rule to exact COBOL IR and source lines."""

    evidence_id: str
    ir_node_id: str
    paragraph_name: str | None = None
    verb: str
    original_statement: str
    source_span: SourceSpan
    source_file_sha256: str | None = None


class ExtractionDiagnostic(BaseModel):
    """Diagnostic emitted during deterministic extraction, AI interpretation, or validation."""

    severity: Literal["INFO", "WARNING", "ERROR"]
    code: str
    message: str
    rule_code: str | None = None
    source_span: SourceSpan | None = None


class AIInterpretationPayload(BaseModel):
    """Structured AI semantic explanation stored strictly separately from deterministic evidence."""

    business_meaning: str
    branch_explanation: str | None = None
    migration_risks: list[str] = Field(default_factory=list)
    ambiguity_status: Literal["CLEAR", "UNKNOWN", "REQUIRES_REVIEW"] = "CLEAR"
    provider: str
    model: str
    prompt_version: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    interpreted_at: datetime


class BusinessRuleSchema(BaseModel):
    """Versioned canonical BusinessRule contract."""

    schema_version: str = RULE_SCHEMA_VERSION
    rule_id: uuid.UUID
    rule_code: str
    rule_fingerprint: str
    project_id: uuid.UUID
    program_id: str
    rule_name: str
    rule_category: RuleCategory
    natural_language_description: str
    formal_expression: RuleExpression
    input_variables: list[RuleVariableRef] = Field(default_factory=list)
    output_variables: list[RuleVariableRef] = Field(default_factory=list)
    conditions: list[RuleCondition] = Field(default_factory=list)
    branches: list[RuleBranchOutcome] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    source_references: list[SourceSpan] = Field(default_factory=list)
    evidence: list[RuleEvidence] = Field(default_factory=list)
    extraction_method: ExtractionMethod
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_rationale: str
    validation_status: RuleValidationStatus
    ambiguity_notes: list[str] = Field(default_factory=list)
    ai_interpretation: AIInterpretationPayload | None = None
    review_comment: str | None = None
    created_at: datetime
    updated_at: datetime


class RuleDependencyNode(BaseModel):
    """Node in the Business Rule Dependency Graph."""

    id: str
    label: str
    node_type: Literal["VARIABLE", "RULE", "PROCEDURE", "OUTPUT"]
    rule_id: str | None = None
    program_id: str | None = None
    source_references: list[SourceSpan] = Field(default_factory=list)


class RuleDependencyEdge(BaseModel):
    """Directed dependency edge preserving rule IDs and source references."""

    id: str
    source: str
    target: str
    relationship_type: Literal[
        "INPUT_TO_RULE",
        "DERIVED_BY_RULE",
        "RULE_DEPENDS_ON_RULE",
        "RULE_IN_PROCEDURE",
        "CONDITIONAL_DEPENDENCY",
    ]
    rule_id: str | None = None
    source_references: list[SourceSpan] = Field(default_factory=list)


class RuleDependencyGraph(BaseModel):
    """API-ready JSON graph describing rule, variable, and procedure relationships."""

    nodes: list[RuleDependencyNode] = Field(default_factory=list)
    edges: list[RuleDependencyEdge] = Field(default_factory=list)


class RuleExtractRequest(BaseModel):
    enable_ai_interpretation: bool = True
    max_rules_for_ai: int = Field(default=30, ge=1, le=200)


class RuleValidationRequest(BaseModel):
    status: Literal["VALIDATED", "REQUIRES_REVIEW", "REJECTED"]
    comment: str | None = Field(default=None, max_length=2000)
    reviewer: str = Field(default="architect", min_length=1, max_length=200)


class RuleExtractionRunSummary(BaseModel):
    run_id: uuid.UUID
    project_id: uuid.UUID
    status: str
    extraction_method: ExtractionMethod
    llm_provider: str | None = None
    llm_model: str | None = None
    total_rules_extracted: int
    validated_count: int
    ambiguous_count: int
    unsupported_count: int
    diagnostics: list[ExtractionDiagnostic] = Field(default_factory=list)
    created_at: datetime


class RuleListResponse(BaseModel):
    project_id: uuid.UUID
    total: int
    limit: int
    offset: int
    items: list[BusinessRuleSchema] = Field(default_factory=list)


class RuleSourceTraceResponse(BaseModel):
    rule_id: uuid.UUID
    rule_code: str
    program_id: str
    source_references: list[SourceSpan]
    evidence: list[RuleEvidence]
    source_snippets: list[dict[str, object]] = Field(default_factory=list)
