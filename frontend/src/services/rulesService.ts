import { apiGet, apiPostJson } from "./apiClient";
import type {
  BusinessRuleItem,
  RuleDependencyGraph,
  RuleExtractionRunSummary,
  RuleListResponse,
  RuleSourceTraceResponse,
} from "../types/rules";

export function extractBusinessRules(
  projectId: string,
  enableAiInterpretation: boolean,
): Promise<RuleExtractionRunSummary> {
  return apiPostJson<RuleExtractionRunSummary>(`/api/v1/projects/${projectId}/rules/extract`, {
    enable_ai_interpretation: enableAiInterpretation,
    max_rules_for_ai: 30,
  });
}

export function listBusinessRules(
  projectId: string,
  params?: { category?: string; validation_status?: string; limit?: number; offset?: number },
): Promise<RuleListResponse> {
  const qs = new URLSearchParams();
  if (params?.category) qs.set("category", params.category);
  if (params?.validation_status) qs.set("validation_status", params.validation_status);
  if (params?.limit) qs.set("limit", String(params.limit));
  if (params?.offset) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return apiGet<RuleListResponse>(`/api/v1/projects/${projectId}/rules${query ? `?${query}` : ""}`);
}

export function getBusinessRule(projectId: string, ruleId: string): Promise<BusinessRuleItem> {
  return apiGet<BusinessRuleItem>(`/api/v1/projects/${projectId}/rules/${ruleId}`);
}

export function getRuleDependencyGraph(projectId: string): Promise<RuleDependencyGraph> {
  return apiGet<RuleDependencyGraph>(`/api/v1/projects/${projectId}/rules/graph`);
}

export function getRuleSourceTrace(projectId: string, ruleId: string): Promise<RuleSourceTraceResponse> {
  return apiGet<RuleSourceTraceResponse>(`/api/v1/projects/${projectId}/rules/${ruleId}/source`);
}

export function listRuleExtractionRuns(projectId: string): Promise<RuleExtractionRunSummary[]> {
  return apiGet<RuleExtractionRunSummary[]>(`/api/v1/projects/${projectId}/rules/extraction-runs`);
}

export function validateBusinessRule(
  projectId: string,
  ruleId: string,
  payload: { status: "VALIDATED" | "REQUIRES_REVIEW" | "REJECTED"; comment?: string; reviewer?: string },
): Promise<BusinessRuleItem> {
  return apiPostJson<BusinessRuleItem>(`/api/v1/projects/${projectId}/rules/${ruleId}/validate`, payload);
}
