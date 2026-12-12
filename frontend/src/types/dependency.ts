export interface GeneratedAdapterArtifact {
  relative_path: string;
  adapter_name: string;
  artifact_kind: string;
  sha256: string;
  content: string;
}

export interface AdapterExecutionOutput {
  adapter_name: string;
  dependency_id: string;
  dependency_name: string;
  category: string;
  capabilities: string[];
  compatible: boolean;
  feasibility: string;
  migration_plan_steps: string[];
  generated_artifacts: GeneratedAdapterArtifact[];
  validation_requirements: string[];
  warnings: string[];
  requires_human_review: boolean;
}

export interface DependencyInventoryItem {
  id: string;
  dependency_code: string;
  name: string;
  category: string;
  related_program: string;
  migration_feasibility: string;
  modernization_group: string;
  risk_level: string;
  human_review_status: string;
  review_comment: string | null;
  details: Record<string, unknown>;
}

export interface DependencyModernizationEntry {
  dependency_id: string;
  original_technology: string;
  dependency_name: string;
  related_program: string;
  original_source_references: string[];
  current_behavior: string;
  target_technology: string;
  proposed_architecture: string;
  generated_artifacts: string[];
  validation_requirements: string[];
  migration_blockers: string[];
  human_review_status: string;
  modernization_group: string;
}

export interface DependencyModernizationReport {
  plan_id: string;
  project_id: string;
  generated_at: string;
  output_dir: string | null;
  total_dependencies: number;
  automatically_migrated: DependencyModernizationEntry[];
  partially_migrated: DependencyModernizationEntry[];
  requires_human_review: DependencyModernizationEntry[];
  unsupported: DependencyModernizationEntry[];
  not_applicable: DependencyModernizationEntry[];
  blockers: string[];
  warnings: string[];
  claim_note: string;
}

export interface DependencyModernizationPlan {
  plan_id: string;
  project_id: string;
  version_number: number;
  output_dir: string | null;
  total_dependencies: number;
  inventories: DependencyInventoryItem[];
  adapter_runs: AdapterExecutionOutput[];
  generated_artifacts: GeneratedAdapterArtifact[];
  report: DependencyModernizationReport;
  created_at: string;
}
