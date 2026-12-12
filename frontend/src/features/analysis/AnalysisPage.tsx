import * as Dialog from "@radix-ui/react-dialog";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderPlus, Play, UploadCloud, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { useWorkspace } from "../../hooks/useWorkspace";
import {
  createProject,
  getAnalysisDependencies,
  getAnalysisDiagnostics,
  getAnalysisOverview,
  getAnalysisStructure,
  getAnalysisVariables,
  getSourceFileContent,
  listProjectSources,
  listProjects,
  triggerProjectAnalysis,
  uploadProjectSources,
} from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import { CobolCodeViewer } from "./components/CobolCodeViewer";
import { DependenciesTab } from "./components/DependenciesTab";
import { DiagnosticsTab } from "./components/DiagnosticsTab";
import { FileTreeExplorer } from "./components/FileTreeExplorer";
import { OverviewTab } from "./components/OverviewTab";
import { StructureTab } from "./components/StructureTab";
import { VariablesTab } from "./components/VariablesTab";

type AnalysisTabKey = "overview" | "structure" | "variables" | "dependencies" | "diagnostics";

export function AnalysisPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { data: sysInfo } = useSystemInfoQuery();
  const { activeProjectId, setActiveProjectId } = useWorkspace();

  const initialProjectId = searchParams.get("projectId") ?? activeProjectId ?? "";
  const [projectId, setProjectId] = useState(initialProjectId);
  const [createOpen, setCreateOpen] = useState(false);
  const [newProjectName, setNewProjectName] = useState("");
  const [selectedFormat, setSelectedFormat] = useState<"auto" | "fixed" | "free">("auto");
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);
  const [highlightLine, setHighlightLine] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<AnalysisTabKey>("overview");

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
    retry: false,
  });

  useEffect(() => {
    if (!projectId && projectsQuery.data && projectsQuery.data.length > 0) {
      const firstId = projectsQuery.data[0].id;
      setProjectId(firstId);
      setActiveProjectId(firstId);
      setSearchParams({ projectId: firstId }, { replace: true });
    }
  }, [projectId, projectsQuery.data, setActiveProjectId, setSearchParams]);

  const sourcesQuery = useQuery({
    queryKey: ["projects", projectId, "sources"],
    queryFn: () => listProjectSources(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });

  useEffect(() => {
    if (sourcesQuery.data && sourcesQuery.data.length > 0 && !selectedFileId) {
      setSelectedFileId(sourcesQuery.data[0].id);
    }
  }, [sourcesQuery.data, selectedFileId]);

  const fileContentQuery = useQuery({
    queryKey: ["projects", projectId, "source", selectedFileId],
    queryFn: () => getSourceFileContent(projectId, selectedFileId!),
    enabled: Boolean(projectId && selectedFileId),
    retry: false,
  });

  const analysisOverviewQuery = useQuery({
    queryKey: ["projects", projectId, "analysis", "overview"],
    queryFn: () => getAnalysisOverview(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });

  const analysisReady = Boolean(analysisOverviewQuery.data);

  const structureQuery = useQuery({
    queryKey: ["projects", projectId, "analysis", "structure"],
    queryFn: () => getAnalysisStructure(projectId),
    enabled: Boolean(projectId && analysisReady && activeTab === "structure"),
    retry: false,
  });

  const variablesQuery = useQuery({
    queryKey: ["projects", projectId, "analysis", "variables"],
    queryFn: () => getAnalysisVariables(projectId),
    enabled: Boolean(projectId && analysisReady && activeTab === "variables"),
    retry: false,
  });

  const dependenciesQuery = useQuery({
    queryKey: ["projects", projectId, "analysis", "dependencies"],
    queryFn: () => getAnalysisDependencies(projectId),
    enabled: Boolean(projectId && analysisReady && activeTab === "dependencies"),
    retry: false,
  });

  const diagnosticsQuery = useQuery({
    queryKey: ["projects", projectId, "analysis", "diagnostics"],
    queryFn: () => getAnalysisDiagnostics(projectId),
    enabled: Boolean(projectId && analysisReady && activeTab === "diagnostics"),
    retry: false,
  });

  const createProjectMutation = useMutation({
    mutationFn: createProject,
    onSuccess: async (proj) => {
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      setProjectId(proj.id);
      setActiveProjectId(proj.id);
      setSelectedFileId(null);
      setSearchParams({ projectId: proj.id });
      setNewProjectName("");
      setCreateOpen(false);
      notify({ title: "Project created", message: `${proj.name} (${proj.cobol_format})`, tone: "success" });
    },
    onError: (err) => {
      notify({ title: "Project creation failed", message: (err as Error).message, tone: "error" });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (files: File[]) => uploadProjectSources(projectId, files, selectedFormat),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "sources"] });
      if (res.files.length > 0) setSelectedFileId(res.files[0].id);
      notify({
        title: "COBOL sources ingested",
        message: `${res.files_uploaded} file(s) hashed (${res.programs_count} programs, ${res.copybooks_count} copybooks).`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({ title: "Upload rejected", message: (err as Error).message, tone: "error" });
    },
  });

  const analyzeMutation = useMutation({
    mutationFn: () => triggerProjectAnalysis(projectId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "analysis"] });
      notify({
        title: "COBOL analysis complete",
        message: "Canonical IR, semantic analysis, and dependency graph updated.",
        tone: "success",
      });
    },
    onError: (err) => {
      notify({ title: "Analysis failed", message: (err as Error).message, tone: "error" });
    },
  });

  const handleCreateProject = (e: FormEvent) => {
    e.preventDefault();
    if (!newProjectName.trim()) return;
    createProjectMutation.mutate({ name: newProjectName.trim(), cobol_format: selectedFormat });
  };

  const handleJumpToLocation = (filePath: string, line: number) => {
    const match = sourcesQuery.data?.find(
      (f) => f.relative_path === filePath || f.relative_path.endsWith(`/${filePath}`),
    );
    if (match) {
      setSelectedFileId(match.id);
      setHighlightLine(line);
    } else {
      notify({
        title: "Source file not in manifest",
        message: `Could not locate '${filePath}' in uploaded files.`,
        tone: "warning",
      });
    }
  };

  const dbNotConfigured =
    (projectsQuery.error instanceof ApiRequestError && projectsQuery.error.status === 503) ||
    sysInfo?.database.status === "not_configured";

  const analysisNotRunYet =
    analysisOverviewQuery.error instanceof ApiRequestError &&
    analysisOverviewQuery.error.status === 404;

  return (
    <div className="space-y-6 pb-6">
      {/* Intelligence Explorer Toolbar — Replaces Old 3-Box Upload Header */}
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            <span>COBOL-PY ANTLR4</span>
            <span>&middot;</span>
            <span>Canonical IR v1.0.0</span>
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
            Code Analysis
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Explore parsed COBOL divisions, AST/IR trees, PIC types, control flow, and unsupported constructs.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Select Project"
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value);
              setActiveProjectId(e.target.value);
              setSelectedFileId(null);
              setHighlightLine(null);
              setSearchParams({ projectId: e.target.value });
            }}
            className="h-8 rounded-md border border-border bg-surface px-3 font-medium text-ink-primary focus:border-accent focus:outline-none"
          >
            <option value="">Select workspace...</option>
            {(projectsQuery.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.files_count} files)
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={dbNotConfigured}
            onClick={() => setCreateOpen(true)}
            className="inline-flex h-8 items-center gap-1 rounded-md border border-border bg-surface px-2.5 font-medium text-ink-primary transition hover:border-border-strong hover:bg-surface-elevated disabled:opacity-40"
          >
            <FolderPlus className="h-3.5 w-3.5 text-accent" /> New
          </button>

          <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border border-border-strong bg-surface px-3 font-medium text-ink-primary transition hover:border-accent hover:bg-surface-elevated">
            <UploadCloud className="h-3.5 w-3.5 text-accent" />
            <span>{uploadMutation.isPending ? "Hashing..." : "Ingest Sources"}</span>
            <input
              type="file"
              multiple
              accept=".cbl,.cob,.cobol,.cpy,.zip"
              disabled={!projectId || uploadMutation.isPending}
              onChange={(e) => {
                const files = e.target.files ? Array.from(e.target.files) : [];
                if (files.length > 0) {
                  uploadMutation.mutate(files);
                  e.target.value = "";
                }
              }}
              className="hidden"
            />
          </label>

          <button
            type="button"
            disabled={!projectId || !sourcesQuery.data?.length || analyzeMutation.isPending}
            onClick={() => analyzeMutation.mutate()}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
          >
            <Play className="h-3.5 w-3.5" />
            {analyzeMutation.isPending ? "Analyzing..." : "Run Static Analysis"}
          </button>
        </div>
      </header>

      {dbNotConfigured && (
        <ErrorBanner
          title="PostgreSQL Persistence Not Configured"
          message="Set DATABASE_URL in .env and run 'alembic upgrade head' (or start Docker Compose PostgreSQL) to upload and persist COBOL projects."
          onRetry={() => void projectsQuery.refetch()}
        />
      )}

      {/* Split Source Tree + Monaco COBOL Code Explorer */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Panel
          title={`Source Explorer (${sourcesQuery.data?.length ?? 0})`}
          description="Immutable COBOL programs & copybooks"
          className="lg:col-span-4"
        >
          {sourcesQuery.isLoading ? (
            <LoadingState label="Loading file manifest..." />
          ) : (
            <FileTreeExplorer
              files={sourcesQuery.data ?? []}
              selectedFileId={selectedFileId}
              onSelectFile={(f) => {
                setSelectedFileId(f.id);
                setHighlightLine(null);
              }}
            />
          )}
        </Panel>

        <Panel
          title="COBOL Source Inspector"
          description="Original lines preserved verbatim with span highlighting"
          className="lg:col-span-8"
          noPadding
        >
          <div className="p-3">
            {fileContentQuery.isLoading ? (
              <LoadingState label="Loading COBOL source..." />
            ) : (
              <CobolCodeViewer
                file={fileContentQuery.data ?? null}
                highlightLine={highlightLine}
                height="430px"
              />
            )}
          </div>
        </Panel>
      </div>

      {/* Canonical IR & Semantic Intelligence Workspace */}
      {projectId && (
        <Panel
          title="Canonical IR & Semantic Intelligence"
          description="Click any paragraph, variable, or diagnostic span to highlight the exact COBOL source line"
          actions={
            <div role="tablist" aria-label="Canonical IR views" className="flex flex-wrap gap-1 rounded-md border border-border bg-canvas/60 p-0.5">
              {(
                [
                  ["overview", "Overview"],
                  ["structure", "AST / IR Structure"],
                  ["variables", "Variables & PIC Types"],
                  ["dependencies", "Call & Data Deps"],
                  ["diagnostics", "Unsupported & Diagnostics"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === key}
                  onClick={() => setActiveTab(key)}
                  className={`rounded px-2.5 py-1 text-xs font-medium transition ${
                    activeTab === key
                      ? "bg-surface-elevated text-ink-primary ring-1 ring-inset ring-border-strong"
                      : "text-ink-muted hover:text-ink-primary"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          }
        >
          {analysisOverviewQuery.isLoading ? (
            <LoadingState label="Loading analysis report..." />
          ) : analysisNotRunYet ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border/80 bg-canvas/50 p-4 text-xs text-ink-secondary">
              <span>
                No static analysis executed yet. Upload COBOL sources and click{" "}
                <strong className="text-ink-primary">Run Static Analysis</strong> to populate IR, variables, and diagnostics.
              </span>
              <StatusBadge label="ANALYSIS PENDING" variant="warning" />
            </div>
          ) : analysisOverviewQuery.isError ? (
            <ErrorBanner
              title="Unable to Load Analysis"
              message={(analysisOverviewQuery.error as Error).message}
              onRetry={() => void analysisOverviewQuery.refetch()}
            />
          ) : analysisOverviewQuery.data ? (
            <>
              {activeTab === "overview" && <OverviewTab overview={analysisOverviewQuery.data} />}
              {activeTab === "structure" &&
                (structureQuery.isLoading ? (
                  <LoadingState label="Loading Canonical IR structure..." />
                ) : structureQuery.data ? (
                  <StructureTab structure={structureQuery.data} onJumpToLocation={handleJumpToLocation} />
                ) : null)}
              {activeTab === "variables" &&
                (variablesQuery.isLoading ? (
                  <LoadingState label="Loading variable metadata..." />
                ) : variablesQuery.data ? (
                  <VariablesTab variablesData={variablesQuery.data} onJumpToLocation={handleJumpToLocation} />
                ) : null)}
              {activeTab === "dependencies" &&
                (dependenciesQuery.isLoading ? (
                  <LoadingState label="Loading dependency graph..." />
                ) : dependenciesQuery.data ? (
                  <DependenciesTab dependencies={dependenciesQuery.data} onJumpToLocation={handleJumpToLocation} />
                ) : null)}
              {activeTab === "diagnostics" &&
                (diagnosticsQuery.isLoading ? (
                  <LoadingState label="Loading parser diagnostics..." />
                ) : diagnosticsQuery.data ? (
                  <DiagnosticsTab diagnosticsData={diagnosticsQuery.data} onJumpToLocation={handleJumpToLocation} />
                ) : null)}
            </>
          ) : null}
        </Panel>
      )}

      <Dialog.Root open={createOpen} onOpenChange={setCreateOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px]" />
          <Dialog.Content className="fixed left-1/2 top-24 z-50 w-[92vw] max-w-md -translate-x-1/2 rounded-xl border border-border-strong bg-surface p-5 shadow-2xl focus:outline-none">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <Dialog.Title className="text-sm font-semibold text-ink-primary">
                Create Analysis Project
              </Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" aria-label="Close" className="text-ink-muted hover:text-ink-primary">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <form onSubmit={handleCreateProject} className="mt-4 space-y-3 text-xs">
              <input
                type="text"
                required
                value={newProjectName}
                onChange={(e) => setNewProjectName(e.target.value)}
                placeholder="Project name..."
                className="w-full rounded-md border border-border bg-canvas px-3 py-2 text-ink-primary"
              />
              <select
                aria-label="COBOL Format"
                value={selectedFormat}
                onChange={(e) => setSelectedFormat(e.target.value as "auto" | "fixed" | "free")}
                className="w-full rounded-md border border-border bg-canvas px-3 py-2 text-ink-primary"
              >
                <option value="auto">Auto-Detect</option>
                <option value="fixed">Fixed Format (Cols 1-72)</option>
                <option value="free">Free Format</option>
              </select>
              <button
                type="submit"
                disabled={!newProjectName.trim() || createProjectMutation.isPending}
                className="w-full rounded-md bg-accent px-4 py-2 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
              >
                Create Project
              </button>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
