import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Code2,
  Columns2,
  FileCode2,
  FolderPlus,
  GitCompare,
  Layers,
  Play,
  RefreshCw,
  Scale,
  Search,
  UploadCloud,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { JavaCodeViewer } from "../../components/code/JavaCodeViewer";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { LifecycleStateStrip } from "../../components/ui/LifecycleStateStrip";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useWorkspace } from "../../hooks/useWorkspace";
import {
  createProject,
  getAnalysisOverview,
  getAnalysisStructure,
  getSourceFileContent,
  listProjectSources,
  listProjects,
  triggerProjectAnalysis,
  uploadProjectSources,
} from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import {
  listProjectDependencyModernizations,
  modernizeProjectDependencies,
} from "../../services/dependencyService";
import {
  getMigrationArtifactContent,
  getMigrationDetail,
  getMigrationTraceability,
  listMigrationArtifacts,
  listProjectMigrations,
  revalidateMigration,
  triggerMigration,
} from "../../services/migrationService";
import { extractBusinessRules, listBusinessRules } from "../../services/rulesService";
import { listMigrationVerifications, triggerVerification } from "../../services/verificationService";
import { CobolCodeViewer } from "../analysis/components/CobolCodeViewer";

export function MigrationStudioPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { activeProjectId, setActiveProjectId } = useWorkspace();

  const [projectId, setProjectId] = useState(
    searchParams.get("projectId") ?? activeProjectId ?? "",
  );
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newFormat, setNewFormat] = useState<"auto" | "fixed" | "free">("auto");
  const [fileFilter, setFileFilter] = useState("");
  const [viewerMode, setViewerMode] = useState<"split" | "cobol" | "java">("split");
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(null);
  const [cobolHighlightLine, setCobolHighlightLine] = useState<number | null>(null);
  const [javaHighlightRange, setJavaHighlightRange] = useState<{ start: number; end: number } | null>(null);
  const [rightTab, setRightTab] = useState<"pipeline" | "structure" | "rules" | "validation">("pipeline");
  const [enableAiPlanner, setEnableAiPlanner] = useState(true);
  const [draggingOver, setDraggingOver] = useState(false);

  // Resizable left explorer & right inspector widths
  const [leftWidth, setLeftWidth] = useState(228);
  const [rightWidth, setRightWidth] = useState(292);
  const dragTarget = useRef<"left" | "right" | null>(null);

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!dragTarget.current) return;
      if (dragTarget.current === "left") {
        setLeftWidth((prev) => Math.max(190, Math.min(400, prev + e.movementX)));
      } else {
        setRightWidth((prev) => Math.max(260, Math.min(460, prev - e.movementX)));
      }
    };
    const onUp = () => {
      dragTarget.current = null;
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, []);

  const projectsQuery = useQuery({ queryKey: ["projects"], queryFn: listProjects, retry: false });
  const projects = Array.isArray(projectsQuery.data) ? projectsQuery.data : [];

  useEffect(() => {
    if (!projectId && projects.length > 0) {
      const id = projects[0].id;
      setProjectId(id);
      setActiveProjectId(id);
      setSearchParams({ projectId: id }, { replace: true });
    }
  }, [projectId, projects, setActiveProjectId, setSearchParams]);

  const handleSelectProject = (id: string) => {
    setProjectId(id);
    setActiveProjectId(id);
    setSelectedSourceId(null);
    setSelectedArtifactId(null);
    setCobolHighlightLine(null);
    setJavaHighlightRange(null);
    setSearchParams(id ? { projectId: id } : {}, { replace: true });
  };

  const sourcesQuery = useQuery({
    queryKey: ["projects", projectId, "sources"],
    queryFn: () => listProjectSources(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });
  const sources = Array.isArray(sourcesQuery.data) ? sourcesQuery.data : [];

  useEffect(() => {
    if (sources.length > 0 && !sources.some((s) => s.id === selectedSourceId)) {
      setSelectedSourceId(sources[0].id);
    }
  }, [sources, selectedSourceId]);

  const cobolFileQuery = useQuery({
    queryKey: ["projects", projectId, "source", selectedSourceId],
    queryFn: () => getSourceFileContent(projectId, selectedSourceId!),
    enabled: Boolean(projectId && selectedSourceId),
    retry: false,
  });

  const analysisQuery = useQuery({
    queryKey: ["projects", projectId, "analysis", "overview"],
    queryFn: () => getAnalysisOverview(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });

  const structureQuery = useQuery({
    queryKey: ["projects", projectId, "analysis", "structure"],
    queryFn: () => getAnalysisStructure(projectId),
    enabled: Boolean(projectId && analysisQuery.data?.report),
    retry: false,
  });

  const rulesQuery = useQuery({
    queryKey: ["projects", projectId, "rules", "studio"],
    queryFn: () => listBusinessRules(projectId, { limit: 50 }),
    enabled: Boolean(projectId),
    retry: false,
  });

  const depsQuery = useQuery({
    queryKey: ["projects", projectId, "dependencies"],
    queryFn: () => listProjectDependencyModernizations(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });

  const migrationsQuery = useQuery({
    queryKey: ["projects", projectId, "migrations"],
    queryFn: () => listProjectMigrations(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });
  const migrations = Array.isArray(migrationsQuery.data) ? migrationsQuery.data : [];
  const activeMigration = migrations[0] ?? null;

  const migrationDetailQuery = useQuery({
    queryKey: ["migrations", activeMigration?.migration_id ?? "", "detail"],
    queryFn: () => getMigrationDetail(activeMigration!.migration_id),
    enabled: Boolean(activeMigration?.migration_id),
    retry: false,
  });

  const artifactsQuery = useQuery({
    queryKey: ["migrations", activeMigration?.migration_id ?? "", "artifacts"],
    queryFn: () => listMigrationArtifacts(activeMigration!.migration_id),
    enabled: Boolean(activeMigration?.migration_id),
    retry: false,
  });
  const artifacts = artifactsQuery.data?.items ?? [];

  const migTraceQuery = useQuery({
    queryKey: ["migrations", activeMigration?.migration_id ?? "", "traceability"],
    queryFn: () => getMigrationTraceability(activeMigration!.migration_id),
    enabled: Boolean(activeMigration?.migration_id),
    retry: false,
  });

  useEffect(() => {
    if (artifacts.length > 0 && !artifacts.some((a) => a.id === selectedArtifactId)) {
      const preferred = artifacts.find((a) => a.relative_path.endsWith(".java")) ?? artifacts[0];
      setSelectedArtifactId(preferred.id);
    }
  }, [artifacts, selectedArtifactId]);

  const javaFileQuery = useQuery({
    queryKey: ["migrations", activeMigration?.migration_id ?? "", "artifact", selectedArtifactId],
    queryFn: () => getMigrationArtifactContent(activeMigration!.migration_id, selectedArtifactId!),
    enabled: Boolean(activeMigration?.migration_id && selectedArtifactId),
    retry: false,
  });

  const verificationsQuery = useQuery({
    queryKey: ["migrations", activeMigration?.migration_id ?? "", "verifications"],
    queryFn: () => listMigrationVerifications(activeMigration!.migration_id),
    enabled: Boolean(activeMigration?.migration_id),
    retry: false,
  });

  const createProjectMut = useMutation({
    mutationFn: createProject,
    onSuccess: async (proj) => {
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      handleSelectProject(proj.id);
      setNewName("");
      setShowCreate(false);
      notify({ title: "Workspace created", message: proj.name, tone: "success" });
    },
    onError: (err) => {
      notify({ title: "Create project failed", message: (err as Error).message, tone: "error" });
    },
  });

  const uploadMut = useMutation({
    mutationFn: (files: File[]) => uploadProjectSources(projectId, files),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "sources"] });
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      notify({
        title: "Sources ingested",
        message: `${res.files_uploaded} file(s) hashed cleanly`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({ title: "Upload failed", message: (err as Error).message, tone: "error" });
    },
  });

  const analyzeMut = useMutation({
    mutationFn: () => triggerProjectAnalysis(projectId),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "analysis"] });
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      notify({
        title: "COBOL static analysis completed",
        message: `${res.report.programs.length} program(s) parsed`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({ title: "Analysis failed", message: (err as Error).message, tone: "error" });
    },
  });

  const extractRulesMut = useMutation({
    mutationFn: () => extractBusinessRules(projectId, true),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "rules"] });
      notify({ title: `Extracted ${res.total_rules_extracted} rules`, tone: "success" });
    },
    onError: (err) => {
      notify({ title: "Rule extraction failed", message: (err as Error).message, tone: "error" });
    },
  });

  const depsMut = useMutation({
    mutationFn: () => modernizeProjectDependencies(projectId),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "dependencies"] });
      notify({ title: `Analyzed ${res.total_dependencies} dependencies`, tone: "info" });
    },
    onError: (err) => {
      notify({ title: "Dependency discovery failed", message: (err as Error).message, tone: "error" });
    },
  });

  const migrateMut = useMutation({
    mutationFn: () => triggerMigration(projectId, enableAiPlanner),
    onSuccess: async (mig) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "migrations"] });
      setViewerMode("split");
      notify({
        title: `Generated ${mig.version_tag}`,
        message: `Compilation: ${mig.compilation_status}`,
        tone: mig.compilation_status === "COMPILED" ? "success" : "warning",
      });
    },
    onError: (err) => {
      notify({ title: "Migration generation failed", message: (err as Error).message, tone: "error" });
    },
  });

  const revalidateMut = useMutation({
    mutationFn: () => revalidateMigration(activeMigration!.migration_id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "migrations"] });
      await queryClient.invalidateQueries({
        queryKey: ["migrations", activeMigration!.migration_id, "detail"],
      });
      notify({ title: "Re-validation & compilation finished", tone: "info" });
    },
  });

  const verifyMut = useMutation({
    mutationFn: () => triggerVerification(activeMigration!.migration_id, {}),
    onSuccess: async (ver) => {
      await queryClient.invalidateQueries({
        queryKey: ["migrations", activeMigration!.migration_id, "verifications"],
      });
      notify({
        title: `Verification ${ver.verdict}`,
        message: `${ver.passed_cases}/${ver.cases_executed} matched`,
        tone: ver.verdict === "FAILED_EQUIVALENCE" ? "error" : "info",
      });
    },
  });

  const handleCreateSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    createProjectMut.mutate({ name: newName.trim(), cobol_format: newFormat });
  };

  const handleDropFiles = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDraggingOver(false);
    if (!projectId) return;
    const files = Array.from(e.dataTransfer.files);
    if (files.length > 0) uploadMut.mutate(files);
  };

  const fQuery = fileFilter.trim().toLowerCase();
  const filteredSources = sources.filter((s) =>
    !fQuery || s.relative_path.toLowerCase().includes(fQuery),
  );
  const filteredArtifacts = artifacts.filter((a) =>
    !fQuery || a.relative_path.toLowerCase().includes(fQuery),
  );

  const [mobilePane, setMobilePane] = useState<"editors" | "explorer" | "inspector">("editors");
  const [showExplorer, setShowExplorer] = useState(true);
  const [showInspector, setShowInspector] = useState(true);
  const [showOutputDrawer, setShowOutputDrawer] = useState(false);
  const [openTabs, setOpenTabs] = useState<Array<{ id: string; kind: "cobol" | "java"; label: string }>>([]);

  useEffect(() => {
    const cf = cobolFileQuery.data;
    if (!cf) return;
    setOpenTabs((prev) =>
      prev.some((t) => t.kind === "cobol" && t.id === cf.id)
        ? prev
        : [...prev, { id: cf.id, kind: "cobol", label: cf.relative_path.split("/").pop() ?? cf.relative_path }],
    );
  }, [cobolFileQuery.data]);

  useEffect(() => {
    const jf = javaFileQuery.data;
    if (!jf) return;
    setOpenTabs((prev) =>
      prev.some((t) => t.kind === "java" && t.id === jf.id)
        ? prev
        : [...prev, { id: jf.id, kind: "java", label: jf.relative_path.split("/").pop() ?? jf.relative_path }],
    );
  }, [javaFileQuery.data]);

  const latestVer = verificationsQuery.data?.runs?.[0] ?? null;
  const migDetail = migrationDetailQuery.data;
  const activeLifecycleStates: string[] = [];
  if (migDetail) {
    activeLifecycleStates.push("GENERATED");
    if (migDetail.validation_status === "PASSED") activeLifecycleStates.push("VALIDATED");
    if (migDetail.compilation_status === "COMPILED") activeLifecycleStates.push("COMPILED");
    if (migDetail.compilation_status === "TOOLING_UNAVAILABLE") {
      activeLifecycleStates.push("TOOLING_UNAVAILABLE");
    }
    if (latestVer) {
      if (
        latestVer.verdict === "VERIFIED_EQUIVALENT" ||
        latestVer.verdict === "PASSED_WITH_COVERAGE_GAPS"
      ) {
        activeLifecycleStates.push("VERIFIED");
      } else if (latestVer.verdict === "TOOLING_UNAVAILABLE") {
        activeLifecycleStates.push("TOOLING_UNAVAILABLE");
      }
    } else {
      activeLifecycleStates.push("NOT_VERIFIED");
    }
    if (migDetail.approval_status === "APPROVED") activeLifecycleStates.push("APPROVED");
    if (migDetail.approval_status === "REJECTED") activeLifecycleStates.push("REJECTED");
    if (
      migDetail.approval_status === "REQUIRES_REVIEW" ||
      migDetail.validation_status === "REQUIRES_REVIEW"
    ) {
      activeLifecycleStates.push("REQUIRES_REVIEW");
    }
  }

  const rulesList = Array.isArray(rulesQuery.data?.items) ? rulesQuery.data.items : [];
  const depsList = Array.isArray(depsQuery.data) ? depsQuery.data : [];
  const analysisProgramsCount = analysisQuery.data?.report?.programs?.length ?? 0;
  const hasAnalysisOverview = Boolean(analysisQuery.data?.report);
  const traceItems = migTraceQuery.data?.items ?? [];

  return (
    <div className="space-y-3">
      {/* Contextual IDE Header Bar */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3.5">
        <div className="min-w-0 space-y-1">
          <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-ink-muted">
            Interactive Workbench · Dual-Language IDE
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-[-0.025em] text-ink-primary">
              Migration Studio
            </h1>
            {activeMigration && (
              <StatusBadge
                label={`${activeMigration.version_tag} · ${activeMigration.compilation_status}`}
                variant={activeMigration.compilation_status === "COMPILED" ? "success" : "warning"}
              />
            )}
          </div>
          <p className="text-xs text-ink-secondary">
            COBOL &harr; Java 21 workstation with deterministic AST extraction, BigDecimal parity, and source-to-target navigation
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Studio project selector"
            value={projectId}
            onChange={(e) => handleSelectProject(e.target.value)}
            className="h-8 rounded-md border border-border bg-surface px-2.5 text-ink-primary focus:border-accent focus:outline-none"
          >
            <option value="">Select workspace...</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setShowCreate(true)}
            className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 font-medium text-ink-primary transition hover:border-border-strong hover:bg-surface-elevated"
          >
            <FolderPlus className="h-3.5 w-3.5 text-accent" /> New
          </button>

          <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border border-border-strong bg-surface px-3 font-medium text-ink-primary transition hover:border-accent hover:bg-surface-elevated">
            <UploadCloud className="h-3.5 w-3.5 text-accent" />
            <span>{uploadMut.isPending ? "Ingesting..." : "Upload Sources"}</span>
            <input
              type="file"
              multiple
              disabled={!projectId || uploadMut.isPending}
              className="hidden"
              onChange={(e) => {
                const picked = Array.from(e.target.files ?? []);
                if (picked.length > 0 && projectId) uploadMut.mutate(picked);
                e.target.value = "";
              }}
            />
          </label>

          {/* Split / Single Editor Switch */}
          <div className="hidden items-center rounded-md border border-border bg-surface p-0.5 sm:inline-flex">
            {(
              [
                ["split", "Split View", Columns2],
                ["cobol", "COBOL", FileCode2],
                ["java", "Java 21", Code2],
              ] as const
            ).map(([modeKey, label, Icon]) => (
              <button
                key={modeKey}
                type="button"
                onClick={() => setViewerMode(modeKey)}
                className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium transition ${
                  viewerMode === modeKey
                    ? "bg-surface-elevated text-ink-primary"
                    : "text-ink-muted hover:text-ink-primary"
                }`}
              >
                <Icon className="h-3 w-3" /> {label}
              </button>
            ))}
          </div>

          {/* Desktop Pane Visibility Toggles (helpful on 1366px screens) */}
          <div className="hidden items-center gap-1 lg:inline-flex">
            <button
              type="button"
              onClick={() => setShowExplorer((v) => !v)}
              aria-pressed={showExplorer}
              className={`h-8 rounded-md border px-2 text-[11px] font-medium transition ${
                showExplorer
                  ? "border-border bg-surface-elevated text-ink-primary"
                  : "border-border bg-surface text-ink-muted hover:text-ink-primary"
              }`}
            >
              Files
            </button>
            <button
              type="button"
              onClick={() => setShowInspector((v) => !v)}
              aria-pressed={showInspector}
              className={`h-8 rounded-md border px-2 text-[11px] font-medium transition ${
                showInspector
                  ? "border-border bg-surface-elevated text-ink-primary"
                  : "border-border bg-surface text-ink-muted hover:text-ink-primary"
              }`}
            >
              Inspector
            </button>
          </div>
        </div>
      </header>

      {projectsQuery.error instanceof ApiRequestError && (
        <ErrorBanner
          title="Unable to reach workspace API"
          message={projectsQuery.error.message}
          onRetry={() => void projectsQuery.refetch()}
        />
      )}

      {/* Compact Pipeline Bar */}
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border bg-border text-xs md:grid-cols-5">
        {[
          { label: "1. Sources", status: sources.length > 0 ? `${sources.length} Files` : "Empty", ok: sources.length > 0 },
          { label: "2. Analysis IR", status: hasAnalysisOverview ? `${analysisProgramsCount} Programs` : "Not run", ok: hasAnalysisOverview },
          { label: "3. Rules & Deps", status: `${rulesQuery.data?.total ?? 0} Rules · ${depsList[0]?.total_dependencies ?? 0} Deps`, ok: (rulesQuery.data?.total ?? 0) > 0 },
          { label: "4. Java 21 Build", status: activeMigration ? `${activeMigration.version_tag} (${activeMigration.compilation_status})` : "Pending", ok: activeMigration?.compilation_status === "COMPILED" },
          { label: "5. Verification", status: latestVer ? latestVer.verdict : "NOT_VERIFIED", ok: latestVer?.verdict === "VERIFIED_EQUIVALENT" || latestVer?.verdict === "PASSED_WITH_COVERAGE_GAPS" },
        ].map((st) => (
          <div key={st.label} className="flex items-center justify-between bg-surface px-3 py-1.5">
            <div className="min-w-0">
              <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                {st.label}
              </div>
              <div className="truncate font-mono text-[11px] text-ink-primary tabular-nums">{st.status}</div>
            </div>
            {st.ok && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-verified" />}
          </div>
        ))}
      </div>

      {!projectId ? (
        <EmptyState
          icon={Code2}
          title="Select or Create a Modernization Workspace"
          description="Choose a project above or create one to start the COBOL-to-Java IDE workflow."
        />
      ) : (
        <div className="space-y-2">
          {/* Mobile Pane Switcher */}
          <div className="flex items-center gap-1 rounded-md border border-border bg-surface p-1 text-xs lg:hidden">
            {(
              [
                ["editors", "Code Editors"],
                ["explorer", `Files (${sources.length + artifacts.length})`],
                ["inspector", "Inspector"],
              ] as const
            ).map(([paneKey, label]) => (
              <button
                key={paneKey}
                type="button"
                onClick={() => setMobilePane(paneKey)}
                className={`flex-1 rounded px-2.5 py-1.5 text-[11px] font-medium transition ${
                  mobilePane === paneKey
                    ? "bg-surface-elevated text-ink-primary"
                    : "text-ink-muted hover:text-ink-primary"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-col overflow-hidden rounded-lg border border-border bg-surface lg:h-[calc(100vh-225px)] lg:min-h-[540px] lg:flex-row">
            {/* RESIZABLE LEFT PANE: File Explorer with Drag & Drop */}
            {showExplorer && (
              <>
                <aside
                  style={{ ["--pane-w"]: `${leftWidth}px` } as Record<string, string>}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDraggingOver(true);
                  }}
                  onDragLeave={() => setDraggingOver(false)}
                  onDrop={handleDropFiles}
                  className={`${
                    mobilePane === "explorer" ? "flex" : "hidden lg:flex"
                  } w-full shrink-0 flex-col border-b border-border lg:w-[var(--pane-w)] lg:border-b-0 ${
                    draggingOver ? "bg-accent-subtle ring-2 ring-inset ring-accent" : "bg-canvas/40"
                  }`}
                >
            <div className="border-b border-border p-2.5">
              <label className="relative flex items-center">
                <Search className="pointer-events-none absolute left-2 h-3.5 w-3.5 text-ink-muted" />
                <input
                  type="text"
                  value={fileFilter}
                  onChange={(e) => setFileFilter(e.target.value)}
                  placeholder="Filter workspace files..."
                  className="w-full rounded border border-border bg-surface py-1 pl-7 pr-2 text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
                />
              </label>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-2.5 text-xs">
              <div>
                <div className="mb-1.5 flex items-center justify-between px-1 font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                  <span>COBOL Sources ({filteredSources.length})</span>
                </div>
                {filteredSources.length === 0 ? (
                  <div className="rounded border border-dashed border-border p-3 text-center text-[11px] text-ink-muted">
                    Drop `.cbl`, `.cpy`, or `.zip` here
                  </div>
                ) : (
                  <div className="space-y-0.5">
                    {filteredSources.map((src) => {
                      const active = selectedSourceId === src.id;
                      return (
                        <button
                          key={src.id}
                          type="button"
                          onClick={() => {
                            setSelectedSourceId(src.id);
                            setCobolHighlightLine(null);
                            if (viewerMode === "java") setViewerMode("cobol");
                          }}
                          className={`flex w-full items-center justify-between rounded px-2 py-1.5 text-left font-mono text-[11px] transition ${
                            active
                              ? "bg-surface-elevated font-medium text-ink-primary"
                              : "text-ink-secondary hover:bg-surface"
                          }`}
                        >
                          <span className="flex min-w-0 items-center gap-1.5 truncate">
                            <FileCode2 className="h-3.5 w-3.5 shrink-0 text-ink-muted" />
                            <span className="truncate">{src.relative_path}</span>
                          </span>
                          <span className="ml-1 shrink-0 text-[10px] text-ink-muted">
                            {src.classification === "COPYBOOK" ? "CPY" : "CBL"}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between px-1 font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                  <span>Java 21 Target ({filteredArtifacts.length})</span>
                </div>
                {filteredArtifacts.length === 0 ? (
                  <div className="rounded border border-dashed border-border p-3 text-center text-[11px] text-ink-muted">
                    Generate migration to view Java files
                  </div>
                ) : (
                  <div className="space-y-0.5">
                    {filteredArtifacts.map((art) => {
                      const active = selectedArtifactId === art.id;
                      const shortName = art.relative_path.split("/").pop() ?? art.relative_path;
                      return (
                        <button
                          key={art.id}
                          type="button"
                          onClick={() => {
                            setSelectedArtifactId(art.id);
                            setJavaHighlightRange(null);
                            if (viewerMode === "cobol") setViewerMode("java");
                          }}
                          title={art.relative_path}
                          className={`flex w-full items-center justify-between rounded px-2 py-1.5 text-left font-mono text-[11px] transition ${
                            active
                              ? "bg-surface-elevated font-medium text-ink-primary"
                              : "text-ink-secondary hover:bg-surface"
                          }`}
                        >
                          <span className="truncate">{shortName}</span>
                          <span className="ml-1 shrink-0 text-[10px] text-ink-muted tabular-nums">
                            {art.line_count}L
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </aside>

                {/* Left Resize Handle */}
                <div
                  role="separator"
                  aria-orientation="vertical"
                  onMouseDown={() => {
                    dragTarget.current = "left";
                  }}
                  className="hidden w-1 shrink-0 cursor-col-resize bg-border hover:bg-accent lg:block"
                  title="Drag to resize file explorer"
                />
              </>
            )}

          {/* CENTER WORKSPACE: File Tabs + Split / Single Monaco Editors + Output Console */}
          <section
            className={`${
              mobilePane === "editors" ? "flex" : "hidden lg:flex"
            } min-w-0 flex-1 flex-col overflow-hidden bg-canvas`}
          >
            {openTabs.length > 0 && (
              <div
                aria-label="Open Studio File Tabs"
                className="flex items-center gap-0.5 overflow-x-auto border-b border-border bg-surface px-2 pt-1 text-[11px]"
              >
                {openTabs.map((tab) => {
                  const isActive =
                    (tab.kind === "cobol" && tab.id === selectedSourceId) ||
                    (tab.kind === "java" && tab.id === selectedArtifactId);
                  return (
                    <div
                      key={`${tab.kind}:${tab.id}`}
                      className={`group inline-flex shrink-0 items-center gap-1.5 rounded-t border-b-2 px-2.5 py-1.5 font-mono transition ${
                        isActive
                          ? "border-accent bg-canvas text-ink-primary font-medium"
                          : "border-transparent text-ink-muted hover:bg-surface-elevated/60 hover:text-ink-primary"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          if (tab.kind === "cobol") {
                            setSelectedSourceId(tab.id);
                            if (viewerMode === "java") setViewerMode("cobol");
                          } else {
                            setSelectedArtifactId(tab.id);
                            if (viewerMode === "cobol") setViewerMode("java");
                          }
                        }}
                        className="truncate max-w-[160px]"
                      >
                        {tab.label}
                      </button>
                      <button
                        type="button"
                        aria-label={`Close ${tab.label}`}
                        onClick={() =>
                          setOpenTabs((prev) =>
                            prev.filter((t) => !(t.kind === tab.kind && t.id === tab.id)),
                          )
                        }
                        className="rounded p-0.5 text-ink-muted opacity-60 hover:bg-surface-elevated hover:text-ink-primary hover:opacity-100"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="flex flex-1 flex-col gap-2 overflow-auto p-3 lg:flex-row">
              {(viewerMode === "split" || viewerMode === "cobol") && (
                <div className="min-w-0 flex-1">
                  {cobolFileQuery.isLoading ? (
                    <LoadingState label="Loading COBOL file..." />
                  ) : (
                    <CobolCodeViewer
                      file={cobolFileQuery.data ?? null}
                      highlightLine={cobolHighlightLine}
                      height={showOutputDrawer ? "calc(100vh - 445px)" : "calc(100vh - 355px)"}
                    />
                  )}
                </div>
              )}

              {(viewerMode === "split" || viewerMode === "java") && (
                <div className="min-w-0 flex-1">
                  {javaFileQuery.isLoading ? (
                    <LoadingState label="Loading Java artifact..." />
                  ) : (
                    <JavaCodeViewer
                      file={javaFileQuery.data ?? null}
                      highlightRange={javaHighlightRange}
                      height={showOutputDrawer ? "calc(100vh - 445px)" : "calc(100vh - 355px)"}
                    />
                  )}
                </div>
              )}
            </div>

            {/* Bottom Compilation & Verification Output Console */}
            <div className="border-t border-border bg-surface text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5">
                <button
                  type="button"
                  aria-expanded={showOutputDrawer}
                  onClick={() => setShowOutputDrawer((v) => !v)}
                  className="inline-flex items-center gap-2 font-mono text-[11px] font-medium text-ink-primary hover:text-accent"
                >
                  <span>{showOutputDrawer ? "▾" : "▸"} Output &amp; Verification Console</span>
                </button>
                <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                  {migDetail ? (
                    (() => {
                      const buildStatus = migDetail.compilation?.status ?? migDetail.compilation_status;
                      return (
                        <StatusBadge
                          label={`BUILD: ${buildStatus}`}
                          variant={
                            buildStatus === "COMPILED"
                              ? "success"
                              : buildStatus === "TOOLING_UNAVAILABLE"
                                ? "warning"
                                : "danger"
                          }
                        />
                      );
                    })()
                  ) : (
                    <span className="text-ink-muted">No Java build yet</span>
                  )}
                  {latestVer && (
                    <StatusBadge
                      label={`VERIFY: ${latestVer.verdict} (${latestVer.passed_cases}/${latestVer.cases_executed})`}
                      variant={
                        latestVer.verdict === "VERIFIED_EQUIVALENT"
                          ? "success"
                          : latestVer.verdict === "FAILED_EQUIVALENCE"
                            ? "danger"
                            : "warning"
                      }
                    />
                  )}
                </div>
              </div>
              {showOutputDrawer && (
                <div className="max-h-36 overflow-y-auto border-t border-border bg-canvas px-3 py-2.5 font-mono text-[11px] space-y-1.5">
                  {migDetail ? (
                    <>
                      <div className="text-ink-primary">
                        [{migDetail.version_tag}] Compilation:{" "}
                        {migDetail.compilation?.detail ?? migDetail.compilation_status}
                      </div>
                      <div className="text-ink-secondary">
                        Warnings: {migDetail.report?.warnings?.length ?? 0} · Unsupported Constructs:{" "}
                        {migDetail.report?.unsupported_constructs?.length ?? 0}
                      </div>
                      {latestVer && (
                        <div className="flex flex-wrap items-center justify-between gap-2 text-ink-secondary">
                          <span>
                            Latest Verification v{latestVer.version_number}: {latestVer.verdict} (
                            {latestVer.passed_cases} passed, {latestVer.failed_cases} failed,{" "}
                            {latestVer.inconclusive_cases} inconclusive)
                          </span>
                          <Link
                            to={`/verification?projectId=${projectId}`}
                            className="text-accent hover:underline"
                          >
                            Open Verification Lab &rarr;
                          </Link>
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="text-ink-muted">
                      Run Static Analysis and Generate Java 21 Bundle to inspect build and verification telemetry here.
                    </div>
                  )}
                </div>
              )}
            </div>
          </section>

            {/* Right Resize Handle + Right Pane */}
            {showInspector && (
              <>
                <div
                  role="separator"
                  aria-orientation="vertical"
                  onMouseDown={() => {
                    dragTarget.current = "right";
                  }}
                  className="hidden w-1 shrink-0 cursor-col-resize bg-border hover:bg-accent lg:block"
                  title="Drag to resize inspector"
                />

                <aside
                  style={{ ["--pane-w"]: `${rightWidth}px` } as Record<string, string>}
                  className={`${
                    mobilePane === "inspector" ? "flex" : "hidden lg:flex"
                  } w-full shrink-0 flex-col border-t border-border bg-surface lg:w-[var(--pane-w)] lg:border-t-0`}
                >
            <div className="flex flex-wrap gap-1 border-b border-border px-2.5 py-2 text-[11px]">
              {(
                [
                  ["pipeline", "Workflow"],
                  ["structure", "Structure"],
                  ["rules", "Rules & Deps"],
                  ["validation", "Validation"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setRightTab(key)}
                  className={`rounded px-2.5 py-1 font-medium transition ${
                    rightTab === key
                      ? "bg-surface-elevated text-ink-primary"
                      : "text-ink-muted hover:text-ink-primary"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
              {rightTab === "pipeline" && (
                <div className="space-y-2.5">
                  <button
                    type="button"
                    disabled={sources.length === 0 || analyzeMut.isPending}
                    onClick={() => analyzeMut.mutate()}
                    className="flex w-full items-center justify-between rounded-md border border-border-strong bg-surface-elevated px-3 py-2 font-medium text-ink-primary hover:border-accent disabled:opacity-40"
                  >
                    <span className="flex items-center gap-2">
                      <Play className="h-3.5 w-3.5 text-accent" />
                      {analyzeMut.isPending ? "Analyzing AST & IR..." : "1. Run Static Analysis"}
                    </span>
                    <StatusBadge
                      label={hasAnalysisOverview ? "DONE" : "READY"}
                      variant={hasAnalysisOverview ? "success" : "neutral"}
                    />
                  </button>

                  <button
                    type="button"
                    disabled={!hasAnalysisOverview || extractRulesMut.isPending}
                    onClick={() => extractRulesMut.mutate()}
                    className="flex w-full items-center justify-between rounded-md border border-border-strong bg-surface-elevated px-3 py-2 font-medium text-ink-primary hover:border-accent disabled:opacity-40"
                  >
                    <span className="flex items-center gap-2">
                      <Scale className="h-3.5 w-3.5 text-accent" />
                      {extractRulesMut.isPending ? "Extracting Rules..." : "2. Extract Business Rules"}
                    </span>
                    <StatusBadge
                      label={`${rulesQuery.data?.total ?? 0}`}
                      variant={(rulesQuery.data?.total ?? 0) > 0 ? "info" : "neutral"}
                    />
                  </button>

                  <button
                    type="button"
                    disabled={!hasAnalysisOverview || depsMut.isPending}
                    onClick={() => depsMut.mutate()}
                    className="flex w-full items-center justify-between rounded-md border border-border-strong bg-surface-elevated px-3 py-2 font-medium text-ink-primary hover:border-accent disabled:opacity-40"
                  >
                    <span className="flex items-center gap-2">
                      <Layers className="h-3.5 w-3.5 text-accent" />
                      {depsMut.isPending ? "Modernizing Deps..." : "3. Discover Dependencies"}
                    </span>
                    <StatusBadge
                      label={`${depsList[0]?.total_dependencies ?? 0}`}
                      variant={depsList.length > 0 ? "info" : "neutral"}
                    />
                  </button>

                  <div className="rounded-md border border-border bg-canvas/50 p-3 space-y-2">
                    <label className="flex items-center gap-2 text-[11px] text-ink-secondary">
                      <input
                        type="checkbox"
                        checked={enableAiPlanner}
                        onChange={(e) => setEnableAiPlanner(e.target.checked)}
                      />
                      Hybrid AI Planner (BigDecimal deterministic core)
                    </label>
                    <button
                      type="button"
                      disabled={!hasAnalysisOverview || migrateMut.isPending}
                      onClick={() => migrateMut.mutate()}
                      className="flex w-full items-center justify-center gap-2 rounded-md bg-accent px-3 py-2 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
                    >
                      <Code2 className="h-3.5 w-3.5" />
                      {migrateMut.isPending ? "Generating Java 21..." : "4. Generate Java 21 Bundle"}
                    </button>
                  </div>

                  {activeMigration && (
                    <div className="space-y-2 pt-1">
                      <button
                        type="button"
                        disabled={revalidateMut.isPending}
                        onClick={() => revalidateMut.mutate()}
                        className="flex w-full items-center justify-center gap-2 rounded-md border border-border-strong bg-surface-elevated px-3 py-1.5 font-medium text-ink-primary hover:border-accent disabled:opacity-40"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        {revalidateMut.isPending ? "Compiling in Sandbox..." : "Re-Validate & Compile"}
                      </button>
                      <button
                        type="button"
                        disabled={verifyMut.isPending}
                        onClick={() => verifyMut.mutate()}
                        className="flex w-full items-center justify-center gap-2 rounded-md border border-verified/40 bg-verified/15 px-3 py-2 font-medium text-verified transition hover:bg-verified/20 disabled:opacity-40"
                      >
                        <GitCompare className="h-3.5 w-3.5" />
                        {verifyMut.isPending ? "Running Sandboxes..." : "5. Run Verification Lab"}
                      </button>
                    </div>
                  )}

                  {traceItems.length > 0 && (
                    <div className="space-y-1.5 pt-2">
                      <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                        Jump Source &harr; Java ({traceItems.length})
                      </div>
                      <div className="max-h-40 space-y-1 overflow-y-auto">
                        {traceItems.slice(0, 10).map((t) => (
                          <button
                            key={t.trace_id}
                            type="button"
                            onClick={() => {
                              const srcMatch = sources.find((s) => s.relative_path === t.original_file);
                              const artMatch = artifacts.find((a) => a.relative_path === t.generated_file);
                              if (srcMatch) setSelectedSourceId(srcMatch.id);
                              if (artMatch) setSelectedArtifactId(artMatch.id);
                              setCobolHighlightLine(t.original_start_line);
                              setJavaHighlightRange({
                                start: t.target_start_line,
                                end: t.target_end_line,
                              });
                              setViewerMode("split");
                            }}
                            className="w-full rounded border border-border bg-canvas/50 px-2.5 py-1.5 text-left font-mono text-[11px] hover:border-accent"
                          >
                            <div className="text-ink-primary">
                              {t.original_file}:{t.original_start_line} &rarr; {t.target_method}
                            </div>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {rightTab === "structure" && (
                <div className="space-y-2">
                  {structureQuery.data ? (
                    structureQuery.data.programs.map((prog) => {
                      const divNames = Object.entries(prog.divisions)
                        .filter(([, d]) => d.present)
                        .map(([k]) => k);
                      return (
                        <div key={prog.metadata.program_id} className="rounded border border-border bg-canvas/50 p-2.5 space-y-1.5">
                          <div className="flex items-center justify-between font-mono">
                            <span className="font-semibold text-ink-primary">{prog.metadata.program_id}</span>
                            <StatusBadge label={divNames.join(" · ") || "PROGRAM"} variant="info" />
                          </div>
                          <div className="space-y-1">
                            {prog.paragraphs.map((para) => (
                              <button
                                key={para.name}
                                type="button"
                                onClick={() => setCobolHighlightLine(para.source_span.start_line)}
                                className="flex w-full items-center justify-between rounded bg-surface px-2 py-1 text-left font-mono text-[11px] text-ink-secondary hover:text-ink-primary"
                              >
                                <span>{para.name}</span>
                                <span className="text-ink-muted tabular-nums">
                                  L{para.source_span.start_line}–{para.source_span.end_line}
                                </span>
                              </button>
                            ))}
                          </div>
                        </div>
                      );
                    })
                  ) : (
                    <div className="py-6 text-center text-ink-muted">
                      Run static analysis to inspect COBOL paragraphs &amp; divisions.
                    </div>
                  )}
                </div>
              )}

              {rightTab === "rules" && (
                <div className="space-y-3">
                  <div>
                    <div className="mb-1 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                      <span>Business Rules ({rulesQuery.data?.total ?? 0})</span>
                      <Link to={`/rules?projectId=${projectId}`} className="text-accent hover:underline">
                        Open
                      </Link>
                    </div>
                    <div className="space-y-1.5">
                      {rulesList.slice(0, 8).map((r) => (
                        <div key={r.rule_id} className="rounded border border-border bg-canvas/50 p-2">
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-medium text-ink-primary">{r.rule_code}</span>
                            <StatusBadge label={r.validation_status} variant="info" />
                          </div>
                          <div className="mt-0.5 text-[11px] text-ink-secondary">{r.rule_name}</div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <div className="mb-1 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                      <span>Dependencies ({depsList[0]?.total_dependencies ?? 0})</span>
                      <Link to={`/dependencies?projectId=${projectId}`} className="text-accent hover:underline">
                        Graph
                      </Link>
                    </div>
                    <div className="space-y-1.5">
                      {(depsList[0]?.inventories ?? []).slice(0, 6).map((dep) => (
                        <div key={dep.id} className="flex items-center justify-between rounded border border-border bg-canvas/50 px-2.5 py-1.5 font-mono text-[11px]">
                          <span className="truncate text-ink-primary">{dep.name}</span>
                          <StatusBadge label={dep.category} variant="neutral" />
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {rightTab === "validation" && (
                <div className="space-y-3">
                  {migDetail ? (
                    <>
                      <div className="space-y-1.5">
                        <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                          Lifecycle States
                        </div>
                        <LifecycleStateStrip activeStates={activeLifecycleStates} compact />
                      </div>
                      <div className="rounded border border-border bg-canvas/50 p-2.5 space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-ink-primary">Compiler Gate</span>
                          {(() => {
                            const compStatus = migDetail.compilation?.status ?? migDetail.compilation_status;
                            return (
                              <StatusBadge
                                label={compStatus}
                                variant={
                                  compStatus === "COMPILED"
                                    ? "success"
                                    : compStatus === "COMPILE_FAILED"
                                      ? "danger"
                                      : "warning"
                                }
                              />
                            );
                          })()}
                        </div>
                        <p className="text-[11px] text-ink-secondary">
                          {migDetail.compilation?.detail ?? migDetail.compilation_status}
                        </p>
                      </div>
                      <Link
                        to={`/verification?projectId=${projectId}`}
                        className="inline-flex w-full items-center justify-center rounded border border-border-strong bg-surface-elevated px-3 py-1.5 font-medium text-ink-primary hover:border-accent"
                      >
                        Open Verification Lab &rarr;
                      </Link>
                    </>
                  ) : (
                    <div className="py-6 text-center text-ink-muted">
                      Generate Java 21 migration to inspect validation &amp; compiler telemetry.
                    </div>
                  )}
                </div>
              )}
            </div>
          </aside>
              </>
            )}
          </div>
        </div>
      )}

      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent className="top-24 max-w-md translate-y-0">
          <DialogHeader className="border-b border-border pb-3">
            <DialogTitle>New Studio Workspace</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleCreateSubmit} className="space-y-3 text-xs">
            <input
              type="text"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Project name (e.g. payroll-core)"
              className="w-full rounded-md border border-border bg-canvas px-3 py-2 text-ink-primary"
            />
            <select
              value={newFormat}
              onChange={(e) => setNewFormat(e.target.value as "auto" | "fixed" | "free")}
              className="w-full rounded-md border border-border bg-canvas px-3 py-2 text-ink-primary"
            >
              <option value="auto">Auto-Detect Format</option>
              <option value="fixed">Fixed Format</option>
              <option value="free">Free Format</option>
            </select>
            <button
              type="submit"
              disabled={!newName.trim() || createProjectMut.isPending}
              className="w-full rounded-md bg-accent px-4 py-2 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
            >
              Create Workspace
            </button>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
