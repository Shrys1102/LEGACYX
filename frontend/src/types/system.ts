export type HealthState = "ok" | "degraded";
export type DatabaseConnectionState = "connected" | "not_configured" | "unreachable";
export type CapabilityReadiness = "operational" | "foundation_only" | "planned";

export interface DatabaseHealth {
  status: DatabaseConnectionState;
  configured: boolean;
  detail: string;
}

export interface HealthResponse {
  status: HealthState;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  database: DatabaseHealth;
}

export interface SchemaMigrationStatus {
  status: "up_to_date" | "pending_migrations" | "not_initialized" | "not_configured" | "unreachable" | "error";
  current_heads: string[];
  expected_heads: string[];
  missing_tables: string[];
  detail: string;
}

export interface StorageBoundaryStatus {
  upload_dir: string;
  generated_dir: string;
  max_upload_size_mb: number;
  max_archive_files: number;
  host_execution_disabled: boolean;
  writable?: boolean;
  free_mb?: number | null;
}

export interface RetentionPolicyStatus {
  artifact_retention_days: number;
  repair_version_retention_count: number;
  audit_retention_days: number;
}

export interface ToolingStatus {
  gnucobol_available: boolean;
  gnucobol_path: string | null;
  java_available: boolean;
  java_path: string | null;
  maven_available: boolean;
  maven_path: string | null;
  docker_available: boolean;
  docker_path: string | null;
  docker_daemon_running?: boolean;
  cobol_runner_available?: boolean;
  java_runner_available?: boolean;
  verification_tooling_available?: boolean;
}

export interface CapabilityItem {
  key: string;
  name: string;
  implemented: boolean;
  status: CapabilityReadiness;
  detail: string;
}

export interface LLMProviderStatus {
  provider: string;
  configured: boolean;
  model: string | null;
}

export interface SystemInfoResponse {
  service: string;
  version: string;
  environment: string;
  application_healthy?: boolean;
  migration_engine_available?: boolean;
  database: DatabaseHealth;
  schema_status?: SchemaMigrationStatus | null;
  storage: StorageBoundaryStatus;
  retention?: RetentionPolicyStatus | null;
  tooling: ToolingStatus;
  llm: LLMProviderStatus;
  capabilities: CapabilityItem[];
}

export interface ProblemDetail {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance: string;
  error_code: string;
  trace_id: string;
}
