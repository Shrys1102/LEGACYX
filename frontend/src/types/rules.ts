import type { SourceSpan } from "./analysis";

export type RuleCategory =
  | "ARITHMETIC"
  | "FINANCIAL"
  | "VALIDATION"
  | "CONDITIONAL"
  | "TRANSACTION"
  | "ELIGIBILITY"
  | "DATA_TRANSFORMATION"
  | "FILE_PROCESSING"
  | "CONTROL_FLOW"
  | "ERROR_HANDLING"
  | "INTER_PROGRAM_INTERACTION";

export type ExtractionMethod = "DETERMINISTIC_IR" | "HYBRID_AI" | "INFERRED";

export type RuleValidationStatus =
  | "EXTRACTED"
  | "VALIDATED"
  | "INFERRED"
  | "AMBIGUOUS"
  | "REQUIRES_REVIEW"
  | "UNSUPPORTED"
  | "REJECTED";

export interface RuleVariableRef {
  name: string;
  role: "INPUT" | "OUTPUT" | "CONDITION";
  data_type: string | null;
  pic_raw: string | null;
  digits: number | null;
  scale: number | null;
  signed: boolean;
  declared: boolean;
  declaration_span: SourceSpan | null;
}

export interface RuleExpression {
  raw_expression: string;
  operation_type: string;
  normalized_expression: string;
  identifiers: string[];
  literals: string[];
}

export interface RuleCondition {
  expression: string;
  polarity: string;
  nesting_depth: number;
  identifiers: string[];
  source_span: SourceSpan | null;
}

export interface RuleBranchOutcome {
  branch_label: string;
  condition: RuleCondition;
  assignments: string[];
  statement_ids: string[];
  source_span: SourceSpan;
}

export interface RuleEvidence {
  evidence_id: string;
  ir_node_id: string;
  paragraph_name: string | null;
  verb: string;
  original_statement: string;
  source_span: SourceSpan;
  source_file_sha256: string | null;
}

export interface AIInterpretationPayload {
  business_meaning: string;
  branch_explanation: string | null;
  migration_risks: string[];
  ambiguity_status: "CLEAR" | "UNKNOWN" | "REQUIRES_REVIEW";
  provider: string;
  model: string;
  prompt_version: string;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  interpreted_at: string;
}

export interface BusinessRuleItem {
  schema_version: string;
  rule_id: string;
  rule_code: string;
  rule_fingerprint: string;
  project_id: string;
  program_id: string;
  rule_name: string;
  rule_category: RuleCategory;
  natural_language_description: string;
  formal_expression: RuleExpression;
  input_variables: RuleVariableRef[];
  output_variables: RuleVariableRef[];
  conditions: RuleCondition[];
  branches: RuleBranchOutcome[];
  dependencies: string[];
  source_references: SourceSpan[];
  evidence: RuleEvidence[];
  extraction_method: ExtractionMethod;
  confidence: number;
  confidence_rationale: string;
  validation_status: RuleValidationStatus;
  ambiguity_notes: string[];
  ai_interpretation: AIInterpretationPayload | null;
  review_comment: string | null;
  created_at: string;
  updated_at: string;
}

export interface RuleListResponse {
  project_id: string;
  total: number;
  limit: number;
  offset: number;
  items: BusinessRuleItem[];
}

export interface RuleDependencyNode {
  id: string;
  label: string;
  node_type: "VARIABLE" | "RULE" | "PROCEDURE" | "OUTPUT";
  rule_id: string | null;
  program_id: string | null;
  source_references: SourceSpan[];
}

export interface RuleDependencyEdge {
  id: string;
  source: string;
  target: string;
  relationship_type: string;
  rule_id: string | null;
  source_references: SourceSpan[];
}

export interface RuleDependencyGraph {
  nodes: RuleDependencyNode[];
  edges: RuleDependencyEdge[];
}

export interface RuleExtractionRunSummary {
  run_id: string;
  project_id: string;
  status: string;
  extraction_method: ExtractionMethod;
  llm_provider: string | null;
  llm_model: string | null;
  total_rules_extracted: number;
  validated_count: number;
  ambiguous_count: number;
  unsupported_count: number;
  diagnostics: Array<{
    severity: "INFO" | "WARNING" | "ERROR";
    code: string;
    message: string;
    rule_code: string | null;
  }>;
  created_at: string;
}

export interface RuleSourceTraceResponse {
  rule_id: string;
  rule_code: string;
  program_id: string;
  source_references: SourceSpan[];
  evidence: RuleEvidence[];
  source_snippets: Array<{
    file: string;
    file_id: string;
    start_line: number;
    end_line: number;
    context_start_line: number;
    lines: Array<{ line_number: number; text: string }>;
  }>;
}
