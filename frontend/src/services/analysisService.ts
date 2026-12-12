import { apiGet, apiPostJson, apiUploadFiles } from "./apiClient";
import type {
  AnalysisDependenciesResponse,
  AnalysisDiagnosticsResponse,
  AnalysisOverview,
  AnalysisStructureResponse,
  AnalysisVariablesResponse,
  ProjectItem,
  SourceFileContent,
  SourceFileItem,
  SourceUploadResult,
} from "../types/analysis";

export function listProjects(): Promise<ProjectItem[]> {
  return apiGet<ProjectItem[]>("/api/v1/projects");
}

export function createProject(payload: {
  name: string;
  description?: string;
  cobol_format: "auto" | "fixed" | "free";
}): Promise<ProjectItem> {
  return apiPostJson<ProjectItem>("/api/v1/projects", payload);
}

export function listProjectSources(projectId: string): Promise<SourceFileItem[]> {
  return apiGet<SourceFileItem[]>(`/api/v1/projects/${projectId}/source`);
}

export function getSourceFileContent(projectId: string, fileId: string): Promise<SourceFileContent> {
  return apiGet<SourceFileContent>(`/api/v1/projects/${projectId}/source/${fileId}`);
}

export function uploadProjectSources(
  projectId: string,
  files: File[],
  cobolFormat?: string,
): Promise<SourceUploadResult> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file, file.name);
  }
  if (cobolFormat) {
    form.append("cobol_format", cobolFormat);
  }
  return apiUploadFiles<SourceUploadResult>(`/api/v1/projects/${projectId}/source/upload`, form);
}

export function triggerProjectAnalysis(projectId: string): Promise<AnalysisOverview> {
  return apiPostJson<AnalysisOverview>(`/api/v1/projects/${projectId}/analysis`, {});
}

export function getAnalysisOverview(projectId: string): Promise<AnalysisOverview> {
  return apiGet<AnalysisOverview>(`/api/v1/projects/${projectId}/analysis`);
}

export function getAnalysisStructure(projectId: string): Promise<AnalysisStructureResponse> {
  return apiGet<AnalysisStructureResponse>(`/api/v1/projects/${projectId}/analysis/structure`);
}

export function getAnalysisVariables(projectId: string): Promise<AnalysisVariablesResponse> {
  return apiGet<AnalysisVariablesResponse>(`/api/v1/projects/${projectId}/analysis/variables`);
}

export function getAnalysisDependencies(projectId: string): Promise<AnalysisDependenciesResponse> {
  return apiGet<AnalysisDependenciesResponse>(`/api/v1/projects/${projectId}/analysis/dependencies`);
}

export function getAnalysisDiagnostics(projectId: string): Promise<AnalysisDiagnosticsResponse> {
  return apiGet<AnalysisDiagnosticsResponse>(`/api/v1/projects/${projectId}/analysis/diagnostics`);
}
