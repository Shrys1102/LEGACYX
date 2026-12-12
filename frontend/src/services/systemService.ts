import { apiGet } from "./apiClient";
import type { HealthResponse, SystemInfoResponse } from "../types/system";

export function fetchHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>("/api/v1/health");
}

export function fetchSystemInfo(): Promise<SystemInfoResponse> {
  return apiGet<SystemInfoResponse>("/api/v1/system/info");
}
