import { apiDownloadBlob, apiGet } from "./apiClient";
import type {
  AuditChainVerificationResult,
  AuditTimelineResponse,
  ProjectTraceabilityReport,
} from "../types/audit";

export interface AuditEventFilters {
  project_id?: string;
  migration_id?: string;
  event_type?: string;
  actor_role?: string;
  limit?: number;
}

export function fetchAuditEvents(filters: AuditEventFilters = {}): Promise<AuditTimelineResponse> {
  const params = new URLSearchParams();
  if (filters.project_id) params.set("project_id", filters.project_id);
  if (filters.migration_id) params.set("migration_id", filters.migration_id);
  if (filters.event_type) params.set("event_type", filters.event_type);
  if (filters.actor_role) params.set("actor_role", filters.actor_role);
  if (filters.limit) params.set("limit", String(filters.limit));
  const qs = params.toString();
  return apiGet<AuditTimelineResponse>(`/api/v1/audit/events${qs ? `?${qs}` : ""}`);
}

export function verifyAuditChain(projectId?: string): Promise<AuditChainVerificationResult> {
  const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  return apiGet<AuditChainVerificationResult>(`/api/v1/audit/verify${qs}`);
}

export function fetchProjectTraceability(
  projectId: string,
  migrationId?: string,
): Promise<ProjectTraceabilityReport> {
  const qs = migrationId ? `?migration_id=${encodeURIComponent(migrationId)}` : "";
  return apiGet<ProjectTraceabilityReport>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/traceability${qs}`,
  );
}

export async function downloadEvidencePackage(
  projectId: string,
  format: "zip" | "json" | "html",
  migrationId?: string,
): Promise<string> {
  const params = new URLSearchParams({ format });
  if (migrationId) params.set("migration_id", migrationId);
  const path = `/api/v1/projects/${encodeURIComponent(projectId)}/evidence/export?${params.toString()}`;
  const { blob, filename } = await apiDownloadBlob(path);
  const resolvedName = filename || `legacyx-evidence-${projectId}.${format}`;

  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = resolvedName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
  return resolvedName;
}
