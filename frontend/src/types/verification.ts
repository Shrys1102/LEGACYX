export interface ToolProbeResult {
  tool: string;
  available: boolean;
  path: string | null;
  version: string | null;
  detail: string;
}

export interface EnvironmentCapabilityReport {
  overall_status: "TOOLING_AVAILABLE" | "TOOLING_UNAVAILABLE";
  host_execution_blocked: boolean;
  sandbox_ready: boolean;
  os_platform: string;
  java: ToolProbeResult;
  javac: ToolProbeResult;
  maven: ToolProbeResult;
  gnucobol: ToolProbeResult;
  docker: ToolProbeResult;
  docker_daemon_running: boolean;
  docker_daemon_detail: string;
  wsl2_available: boolean;
  wsl2_detail: string;
  python: ToolProbeResult;
  missing_tools: string[];
  install_instructions: Record<string, string>;
}

export interface NormalizationPolicy {
  normalize_line_endings: boolean;
  string_padding_mode: "STRICT_FIXED_WIDTH" | "TRIM_TRAILING_SPACES";
  numeric_comparison_mode: "EXACT_SCALE" | "CANONICAL_DECIMAL_VALUE";
  compare_exit_codes: boolean;
  compare_stderr: boolean;
  ignore_timestamp_patterns: string[];
}

export interface ComparisonItem {
  comparison_type: string;
  field_or_channel: string;
  cobol_value: string | null;
  java_value: string | null;
  comparison_policy: string;
  expected_result: string;
  actual_result: string;
  difference: string | null;
  passed: boolean;
}

export interface CapturedProgramOutput {
  runtime_target: "COBOL" | "JAVA";
  raw_stdout: string;
  raw_stderr: string;
  exit_code: number | null;
  normalized_lines: string[];
  normalized_stderr: string;
  extracted_key_values: Record<string, string>;
  output_sha256: string;
}

export interface VerificationComparisonItem {
  id: string;
  test_code: string;
  program_id: string;
  outcome: "EQUIVALENT" | "NOT_EQUIVALENT" | "INCONCLUSIVE";
  inconclusive_reason: string | null;
  mismatch_categories: string[];
  comparisons: ComparisonItem[];
  cobol_captured: CapturedProgramOutput | null;
  java_captured: CapturedProgramOutput | null;
  summary: string;
}

export interface VerificationTestItem {
  id: string;
  test_code: string;
  program_id: string;
  title: string;
  category: string;
  generation_method: string;
  is_intentionally_invalid: boolean;
  expected_error_or_overflow: boolean;
  expected_behavior: string | null;
  input_values: Record<string, unknown>;
  stdin_lines: string[];
  related_rule_ids: string[];
  source_references: string[];
  execution_status: string;
}

export interface VerificationFailureItem {
  id?: string;
  test_code: string;
  program_id: string;
  likely_category: string;
  confidence: number;
  root_cause_hypothesis: string;
  evidence_summary: string;
  is_hypothesis: boolean;
  auto_applied: boolean;
  generation_mode: string;
  cobol_source_refs: string[];
  java_traceability_refs: Array<{
    trace_id: string;
    generated_file: string;
    target_method: string;
    target_lines: string;
    cobol_file: string;
    cobol_lines: string;
  }>;
  related_rule_ids: string[];
  suggested_review_action: string;
}

export interface VerificationTraceabilityLink {
  test_id: string;
  program_id: string;
  outcome: string;
  related_rule_ids: string[];
  cobol_source_refs: string[];
  java_target_refs: Array<Record<string, unknown>>;
}

export interface EquivalenceReportDocument {
  report_version: string;
  verification_id: string;
  project_id: string;
  migration_id: string;
  version_tag: string;
  generated_at: string;
  run_status: string;
  verdict:
    | "VERIFIED_EQUIVALENT"
    | "PASSED_WITH_COVERAGE_GAPS"
    | "FAILED_EQUIVALENCE"
    | "INCONCLUSIVE"
    | "TOOLING_UNAVAILABLE";
  claim_scope: string;
  claim_rationale: string;
  source_hashes: Record<string, string>;
  generated_artifact_hashes: Record<string, string>;
  compiler_versions: Record<string, string | null>;
  runtime_versions: Record<string, string | null>;
  test_suite_id: string;
  total_cases: number;
  cases_executed: number;
  eligible_completed_comparisons: number;
  passed_cases: number;
  failed_cases: number;
  inconclusive_cases: number;
  compilation_failures: number;
  execution_failures: number;
  match_percentage: number | null;
  business_rule_coverage_pct: number;
  covered_rule_ids: string[];
  uncovered_rule_ids: string[];
  untested_areas: string[];
  decimal_comparisons_total: number;
  decimal_comparisons_passed: number;
  traceability_links: VerificationTraceabilityLink[];
  tooling_report?: EnvironmentCapabilityReport | null;
}

export interface VerificationSummary {
  verification_id: string;
  project_id: string;
  migration_id: string;
  test_suite_id: string | null;
  version_number: number;
  run_status: string;
  verdict:
    | "VERIFIED_EQUIVALENT"
    | "PASSED_WITH_COVERAGE_GAPS"
    | "FAILED_EQUIVALENCE"
    | "INCONCLUSIVE"
    | "TOOLING_UNAVAILABLE";
  claim_scope: string;
  total_cases: number;
  cases_executed: number;
  passed_cases: number;
  failed_cases: number;
  inconclusive_cases: number;
  match_percentage: number | null;
  business_rule_coverage_pct: number;
  created_at: string;
  updated_at: string;
}

export interface VerificationDetail extends VerificationSummary {
  preflight: EnvironmentCapabilityReport;
  normalization_policy: NormalizationPolicy;
  report: EquivalenceReportDocument;
}
