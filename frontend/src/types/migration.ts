import type { SourceSpan } from "./analysis";

export interface MigrationSummary {
  migration_id: string;
  project_id: string;
  version_number: number;
  version_tag: string;
  lifecycle_state: string;
  validation_status: string;
  compilation_status: string;
  verification_status: string;
  approval_status: string;
  reviewer: string | null;
  review_comment: string | null;
  reviewed_at: string | null;
  artifacts_count: number;
  created_at: string;
  updated_at: string;
}

export interface CodeValidationResult {
  is_valid: boolean;
  checks_run: string[];
  diagnostics: Array<{
    severity: string;
    code: string;
    file: string;
    line: number | null;
    message: string;
  }>;
}

export interface CompilationResult {
  status: string;
  executed_in_sandbox: boolean;
  docker_image: string;
  exit_code: number | null;
  detail: string;
  diagnostics: Array<{
    file: string;
    line: number | null;
    column: number | null;
    message: string;
    linked_ir_node_id: string | null;
    linked_cobol_file: string | null;
    linked_cobol_line: number | null;
  }>;
}

export interface MigrationReport {
  report_version: string;
  migration_id: string;
  project_id: string;
  version_tag: string;
  generated_at: string;
  lifecycle_state: string;
  validation_status: string;
  compilation_status: string;
  verification_status: string;
  approval_status: string;
  planning_mode: string;
  units_count: number;
  generated_files_count: number;
  traceability_entries_count: number;
  unsupported_constructs_count: number;
  unsupported_constructs: Array<Record<string, unknown>>;
  warnings: string[];
  dependency_blockers: string[];
}

export interface MigrationDetail extends MigrationSummary {
  output_dir: string;
  validation: CodeValidationResult;
  compilation: CompilationResult;
  report: MigrationReport;
}

export interface TypeMappingRecord {
  variable_name: string;
  source_pic: string | null;
  source_usage: string;
  source_category: string;
  target_java_type: string;
  conversion_logic: string;
  digits: number | null;
  scale: number | null;
  signed: boolean;
  is_supported: boolean;
  warnings: string[];
}

export interface MigrationPlan {
  plan_version: string;
  project_id: string;
  base_package: string;
  planning_mode: string;
  llm_provider: string | null;
  llm_model: string | null;
  units: Array<{
    program_id: string;
    source_filename: string;
    target_package: string;
    target_service_class: string;
    target_state_class: string;
    target_entrypoint_class: string;
    supportability_tier: string;
    type_mappings: TypeMappingRecord[];
    business_rule_codes: string[];
  }>;
  shared_copybook_models: string[];
  dependency_plan: {
    decisions: Array<{
      source_dependency: string;
      dependency_kind: string;
      support_level: string;
      target_java_strategy: string;
      recommendation: string;
      source_span: SourceSpan | null;
    }>;
    blockers: string[];
    warnings: string[];
  };
  transformation_strategy: string;
  potential_risks: string[];
  unsupported_constructs: Array<Record<string, unknown>>;
  human_review_requirements: string[];
  validation_requirements: string[];
  warnings: string[];
}

export interface GeneratedArtifactSummary {
  id: string;
  relative_path: string;
  artifact_type: string;
  sha256: string;
  line_count: number;
  compile_status: string;
  approval_status: string;
  created_at: string;
}

export interface GeneratedArtifactDetail extends GeneratedArtifactSummary {
  content: string;
}

export interface MigrationTraceabilityEntry {
  trace_id: string;
  program_id: string;
  generated_file: string;
  target_class: string;
  target_method: string;
  target_start_line: number;
  target_end_line: number;
  original_file: string;
  original_start_line: number;
  original_end_line: number;
  ir_node_id: string;
  business_rule_ids: string[];
  transformation_method: string;
  validation_status: string;
}
