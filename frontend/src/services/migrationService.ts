import { apiGet, apiPostJson } from "./apiClient";
import type {
  GeneratedArtifactDetail,
  GeneratedArtifactSummary,
  MigrationDetail,
  MigrationPlan,
  MigrationSummary,
  MigrationTraceabilityEntry,
} from "../types/migration";

export function triggerMigration(
  projectId: string,
  enableAiPlanner: boolean,
): Promise<MigrationDetail> {
  return apiPostJson<MigrationDetail>(`/api/v1/projects/${projectId}/migrations`, {
    enable_ai_planner: enableAiPlanner,
    base_package: "com.legacyx.migrated",
  });
}

export function listProjectMigrations(projectId: string): Promise<MigrationSummary[]> {
  return apiGet<MigrationSummary[]>(`/api/v1/projects/${projectId}/migrations`);
}

export function getMigrationDetail(migrationId: string): Promise<MigrationDetail> {
  return apiGet<MigrationDetail>(`/api/v1/migrations/${migrationId}`);
}

export function getMigrationPlan(migrationId: string): Promise<MigrationPlan> {
  return apiGet<MigrationPlan>(`/api/v1/migrations/${migrationId}/plan`);
}

export function listMigrationArtifacts(
  migrationId: string,
): Promise<{ migration_id: string; total: number; items: GeneratedArtifactSummary[] }> {
  return apiGet(`/api/v1/migrations/${migrationId}/artifacts`);
}

export function getMigrationArtifactContent(
  migrationId: string,
  artifactId: string,
): Promise<GeneratedArtifactDetail> {
  return apiGet<GeneratedArtifactDetail>(`/api/v1/migrations/${migrationId}/artifacts/${artifactId}`);
}

export function getMigrationTraceability(
  migrationId: string,
): Promise<{ migration_id: string; total: number; items: MigrationTraceabilityEntry[] }> {
  return apiGet(`/api/v1/migrations/${migrationId}/traceability`);
}

export function revalidateMigration(migrationId: string): Promise<{
  migration_id: string;
  lifecycle_state: string;
}> {
  return apiPostJson(`/api/v1/migrations/${migrationId}/validate`, {});
}

export function approveMigration(
  migrationId: string,
  payload: { reviewer: string; comment?: string },
): Promise<MigrationSummary> {
  return apiPostJson<MigrationSummary>(`/api/v1/migrations/${migrationId}/approve`, payload);
}

export function rejectMigration(
  migrationId: string,
  payload: { reviewer: string; comment?: string },
): Promise<MigrationSummary> {
  return apiPostJson<MigrationSummary>(`/api/v1/migrations/${migrationId}/reject`, payload);
}
