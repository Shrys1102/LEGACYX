import { apiGet, apiPostJson } from "./apiClient";
import type {
  DependencyInventoryItem,
  DependencyModernizationPlan,
} from "../types/dependency";

export function modernizeProjectDependencies(
  projectId: string,
  basePackage = "com.legacyx.migrated",
): Promise<DependencyModernizationPlan> {
  return apiPostJson<DependencyModernizationPlan>(
    `/api/v1/projects/${projectId}/dependencies/modernize`,
    { base_package: basePackage },
  );
}

export function listProjectDependencyModernizations(
  projectId: string,
): Promise<DependencyModernizationPlan[]> {
  return apiGet<DependencyModernizationPlan[]>(
    `/api/v1/projects/${projectId}/dependencies/modernization`,
  );
}

export function reviewDependencyItem(
  inventoryId: string,
  decision: "ACCEPTED" | "BLOCKED" | "NEEDS_CHANGES",
  reviewer: string,
  comment?: string,
): Promise<DependencyInventoryItem> {
  return apiPostJson<DependencyInventoryItem>(
    `/api/v1/dependencies/${inventoryId}/review`,
    { decision, reviewer, comment },
  );
}
