export interface StructuredFailureAnalysis {
  verification_id: string;
  migration_id: string;
  failed_test_code: string;
  program_id: string;
  test_category: string;
  original_source_refs: string[];
  generated_java_refs: Array<Record<string, unknown>>;
  ir_node_ids: string[];
  business_rule_ids: string[];
  cobol_statements: string[];
  java_statements: string[];
  original_output: string;
  generated_output: string;
  failure_category: string;
  diagnosis_status: string;
  evidence_notes: string[];
}

export interface RootCauseAnalysisOutput {
  failure_summary: string;
  suspected_root_cause: string;
  supporting_evidence: string[];
  affected_source_statements: string[];
  affected_java_statements: string[];
  proposed_correction: string;
  expected_behavioral_impact: string;
  risk_level: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  confidence: number;
  confidence_methodology: string;
  required_regression_tests: string[];
  human_review_required: boolean;
  is_confirmed: boolean;
  generation_mode: string;
  target_file_hint: string | null;
}

export interface DiagnosisDetail {
  diagnosis_id: string;
  verification_run_id: string;
  test_code: string;
  program_id: string;
  failure_category: string;
  diagnosis_status: string;
  confidence: number;
  root_cause_hypothesis: string;
  evidence_summary: string;
  is_hypothesis: boolean;
  generation_mode: string;
  cobol_source_refs: string[];
  related_rule_ids: string[];
  original_output: string;
  generated_output: string;
  analysis: StructuredFailureAnalysis | null;
  rca: RootCauseAnalysisOutput | null;
  created_at: string;
}

export interface RepairPatchItem {
  patch_id: string;
  patch_version: number;
  target_relative_path: string;
  original_sha256: string;
  patched_sha256: string;
  unified_diff: string;
  patch_applicable: boolean;
  static_validation_passed: boolean;
  static_validation_errors: string[];
  created_at: string;
}

export interface RepairApprovalItem {
  id: string;
  decision: string;
  reviewer: string;
  comment: string | null;
  created_at: string;
}

export interface RepairExecutionItem {
  id: string;
  source_migration_run_id: string;
  new_migration_run_id: string | null;
  execution_status: string;
  compilation_status: string;
  detail: string;
  created_at: string;
}

export interface RegressionDeltaComparison {
  previous_verification_id: string;
  new_verification_id: string;
  previous_passed: number;
  previous_failed: number;
  new_passed: number;
  new_failed: number;
  new_verdict: string;
  new_run_status: string;
  correction_verified: boolean;
  final_repair_status: string;
  summary: string;
}

export interface RepairRegressionItem {
  id: string;
  previous_verification_id: string;
  new_verification_id: string;
  correction_verified: boolean;
  final_status: string;
  delta: RegressionDeltaComparison;
  created_at: string;
}

export interface RepairProposalDetail {
  repair_id: string;
  project_id: string;
  migration_run_id: string;
  verification_run_id: string;
  diagnosis_id: string;
  attempt_number: number;
  max_attempts: number;
  status: string;
  target_relative_path: string;
  risk_level: string;
  summary: string;
  applied_migration_run_id: string | null;
  rolled_back_at: string | null;
  patches: RepairPatchItem[];
  approvals: RepairApprovalItem[];
  executions: RepairExecutionItem[];
  regressions: RepairRegressionItem[];
  created_at: string;
  updated_at: string;
}
