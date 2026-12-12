import { apiGet, apiPostJson } from "./apiClient";
import type {
  EnvironmentCapabilityReport,
  EquivalenceReportDocument,
  NormalizationPolicy,
  VerificationComparisonItem,
  VerificationDetail,
  VerificationFailureItem,
  VerificationSummary,
  VerificationTestItem,
} from "../types/verification";

export function getVerificationPreflight(): Promise<EnvironmentCapabilityReport> {
  return apiGet<EnvironmentCapabilityReport>("/api/v1/verifications/preflight");
}

export function triggerVerification(
  migrationId: string,
  options?: {
    normalization_policy?: Partial<NormalizationPolicy>;
    enable_ai_tests?: boolean;
    enable_ai_diagnosis?: boolean;
  },
): Promise<VerificationDetail> {
  return apiPostJson<VerificationDetail>(
    `/api/v1/migrations/${migrationId}/verification`,
    options ?? {},
  );
}

export function listMigrationVerifications(migrationId: string): Promise<{
  migration_id: string;
  runs: VerificationSummary[];
  latest_report: EquivalenceReportDocument | null;
}> {
  return apiGet(`/api/v1/migrations/${migrationId}/verification`);
}

export function getVerificationDetail(verificationId: string): Promise<VerificationDetail> {
  return apiGet<VerificationDetail>(`/api/v1/verifications/${verificationId}`);
}

export function listVerificationTests(
  verificationId: string,
  filters?: { outcome?: string; category?: string; invalidOnly?: boolean },
): Promise<{
  verification_id: string;
  total: number;
  items: VerificationTestItem[];
}> {
  const params = new URLSearchParams();
  if (filters?.outcome && filters.outcome !== "ALL") {
    params.set("outcome", filters.outcome);
  }
  if (filters?.category && filters.category !== "ALL") {
    params.set("category", filters.category);
  }
  if (filters?.invalidOnly) {
    params.set("invalid_only", "true");
  }
  const qs = params.toString();
  return apiGet(`/api/v1/verifications/${verificationId}/tests${qs ? `?${qs}` : ""}`);
}

export function listVerificationComparisons(
  verificationId: string,
  outcome?: string,
): Promise<{
  verification_id: string;
  total: number;
  items: VerificationComparisonItem[];
}> {
  const qs = outcome && outcome !== "ALL" ? `?outcome=${encodeURIComponent(outcome)}` : "";
  return apiGet(`/api/v1/verifications/${verificationId}/comparisons${qs}`);
}

export function getVerificationReport(verificationId: string): Promise<EquivalenceReportDocument> {
  return apiGet<EquivalenceReportDocument>(`/api/v1/verifications/${verificationId}/report`);
}

export function rerunVerification(
  verificationId: string,
  onlyFailedAndBoundary = false,
): Promise<VerificationDetail> {
  return apiPostJson<VerificationDetail>(`/api/v1/verifications/${verificationId}/rerun`, {
    only_failed_and_boundary: onlyFailedAndBoundary,
    trigger_reason: onlyFailedAndBoundary ? "TARGETED_FAILURE_AND_BOUNDARY_RERUN" : "FULL_REGRESSION_RERUN",
  });
}

export function listVerificationFailures(verificationId: string): Promise<{
  verification_id: string;
  total: number;
  items: VerificationFailureItem[];
}> {
  return apiGet(`/api/v1/verifications/${verificationId}/failures`);
}
