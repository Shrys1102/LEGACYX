import { apiGet, apiPostJson } from "./apiClient";
import type { DiagnosisDetail, RepairProposalDetail } from "../types/repair";

export function diagnoseVerificationFailures(
  verificationId: string,
  enableAiRca = true,
): Promise<DiagnosisDetail[]> {
  return apiPostJson<DiagnosisDetail[]>(
    `/api/v1/verifications/${verificationId}/diagnose`,
    { enable_ai_rca: enableAiRca },
  );
}

export function listVerificationDiagnoses(verificationId: string): Promise<DiagnosisDetail[]> {
  return apiGet<DiagnosisDetail[]>(`/api/v1/verifications/${verificationId}/diagnoses`);
}

export function proposeFixForDiagnosis(
  diagnosisId: string,
  options?: {
    target_relative_path?: string;
    search_snippet?: string;
    replace_snippet?: string;
    explicit_patched_content?: string;
  },
): Promise<RepairProposalDetail> {
  return apiPostJson<RepairProposalDetail>(
    `/api/v1/diagnoses/${diagnosisId}/propose-fix`,
    options ?? {},
  );
}

export function listMigrationRepairs(migrationId: string): Promise<RepairProposalDetail[]> {
  return apiGet<RepairProposalDetail[]>(`/api/v1/migrations/${migrationId}/repairs`);
}

export function approveRepair(
  repairId: string,
  reviewer: string,
  comment?: string,
): Promise<RepairProposalDetail> {
  return apiPostJson<RepairProposalDetail>(`/api/v1/repairs/${repairId}/approve`, {
    reviewer,
    comment,
  });
}

export function rejectRepair(
  repairId: string,
  reviewer: string,
  comment?: string,
): Promise<RepairProposalDetail> {
  return apiPostJson<RepairProposalDetail>(`/api/v1/repairs/${repairId}/reject`, {
    reviewer,
    comment,
  });
}

export function applyRepair(repairId: string): Promise<RepairProposalDetail> {
  return apiPostJson<RepairProposalDetail>(`/api/v1/repairs/${repairId}/apply`, {});
}

export function validateRepair(repairId: string): Promise<RepairProposalDetail> {
  return apiPostJson<RepairProposalDetail>(`/api/v1/repairs/${repairId}/validate`, {});
}

export function rollbackRepair(
  repairId: string,
  reviewer: string,
  comment?: string,
): Promise<RepairProposalDetail> {
  return apiPostJson<RepairProposalDetail>(`/api/v1/repairs/${repairId}/rollback`, {
    reviewer,
    comment,
  });
}
