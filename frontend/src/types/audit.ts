export interface AuditEventItem {
  event_id: string;
  sequence_number: number;
  project_id: string | null;
  actor_id: string | null;
  actor_role: string | null;
  migration_id: string | null;
  version_tag: string | null;
  event_type: string;
  entity_type: string;
  entity_id: string;
  outcome: string;
  correlation_id: string | null;
  artifact_hashes: Record<string, unknown>;
  payload: Record<string, unknown>;
  previous_event_hash: string;
  event_hash: string;
  created_at: string;
}

export interface AuditTimelineResponse {
  total: number;
  items: AuditEventItem[];
}

export interface AuditChainVerificationResult {
  valid: boolean;
  status: "VERIFIED" | "TAMPERED" | "EMPTY" | "LEGACY_UNHASHED_ROWS" | string;
  total_events: number;
  verified_events: number;
  project_events_count: number;
  tampered_event_ids: string[];
  broken_link_event_ids: string[];
  missing_sequence_numbers: number[];
  latest_event_hash: string | null;
  trust_boundary_note: string;
}

export interface TraceabilityChainItem {
  trace_id: string;
  mapping_precision: "EXACT" | "APPROXIMATE" | "INCOMPLETE" | string;
  source_file: string;
  source_sha256: string | null;
  source_line_range: string;
  ast_ir_node_id: string;
  program_id: string;
  migration_ir_element: string;
  business_rules: Array<Record<string, unknown>>;
  generated_file: string;
  target_class: string;
  target_method: string;
  java_line_range: string;
  target_sha256: string | null;
  transformation_method: string;
  validation_status: string;
  dependency_adapters: Array<Record<string, unknown>>;
  test_cases: Array<Record<string, unknown>>;
  cobol_execution_summary: Record<string, unknown>;
  java_execution_summary: Record<string, unknown>;
  comparison_summary: Record<string, unknown>;
  failure_diagnoses: Array<Record<string, unknown>>;
  repair_history: Array<Record<string, unknown>>;
  migration_version: Record<string, unknown>;
  regression_results: Array<Record<string, unknown>>;
}

export interface TraceabilityCompletenessSummary {
  total_cobol_statements: number;
  mapped_cobol_statements: number;
  cobol_coverage_pct: number;
  total_business_rules: number;
  rules_with_java_mapping: number;
  rules_with_test_coverage: number;
  rule_coverage_pct: number;
  total_generated_artifacts: number;
  unmapped_java_artifacts: string[];
  source_elements_without_target: Array<Record<string, unknown>>;
  unsupported_constructs: Array<Record<string, unknown>>;
}

export interface ProjectTraceabilityReport {
  project_id: string;
  project_name: string;
  migration_id: string | null;
  version_tag: string | null;
  lifecycle_states: string[];
  completeness: TraceabilityCompletenessSummary;
  links: TraceabilityChainItem[];
}
