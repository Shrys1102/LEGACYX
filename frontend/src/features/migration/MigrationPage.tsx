import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Play, RefreshCw, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { getSourceFileContent, listProjectSources, listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import {
  approveMigration,
  getMigrationArtifactContent,
  getMigrationDetail,
  getMigrationPlan,
  getMigrationTraceability,
  listMigrationArtifacts,
  listProjectMigrations,
  rejectMigration,
  revalidateMigration,
  triggerMigration,
} from "../../services/migrationService";
import type { MigrationTraceabilityEntry } from "../../types/migration";
import { MigrationPlanPanel } from "./components/MigrationPlanPanel";
import { SideBySideViewer } from "./components/SideBySideViewer";
import { TraceabilityPanel } from "./components/TraceabilityPanel";

type MigrationTab = "comparison" | "plan" | "traceability" | "diagnostics";

export function MigrationPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { data: sysInfo } = useSystemInfoQuery();

  const [projectId, setProjectId] = useState(searchParams.get("projectId") ?? "");
  const [migrationId, setMigrationId] = useState("");
  const [activeTab, setActiveTab] = useState<MigrationTab>("comparison");
  const [enableAiPlanner, setEnableAiPlanner] = useState(true);
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(null);
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
  const [cobolHighlightLine, setCobolHighlightLine] = useState<number | null>(null);
  const [javaHighlightRange, setJavaHighlightRange] = useState<{ start: number; end: number } | null>(null);
  const [reviewComment, setReviewComment] = useState("");

  const projectsQuery = useQuery({ queryKey: ["projects"], queryFn: listProjects, retry: false });

  useEffect(() => {
    if (!projectId && projectsQuery.data && projectsQuery.data.length > 0) {
      const id = projectsQuery.data[0].id;
      setProjectId(id);
      setSearchParams({ projectId: id }, { replace: true });
    }
  }, [projectId, projectsQuery.data, setSearchParams]);

  const migrationsQuery = useQuery({
    queryKey: ["projects", projectId, "migrations"],
    queryFn: () => listProjectMigrations(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });

  useEffect(() => {
    const list = migrationsQuery.data;
    if (list && list.length > 0 && !list.some((m) => m.migration_id === migrationId)) {
      setMigrationId(list[0].migration_id);
    }
  }, [migrationsQuery.data, migrationId]);

  const detailQuery = useQuery({
    queryKey: ["migrations", migrationId, "detail"],
    queryFn: () => getMigrationDetail(migrationId),
    enabled: Boolean(migrationId),
    retry: false,
  });

  const planQuery = useQuery({
    queryKey: ["migrations", migrationId, "plan"],
    queryFn: () => getMigrationPlan(migrationId),
    enabled: Boolean(migrationId && activeTab === "plan"),
    retry: false,
  });

  const artifactsQuery = useQuery({
    queryKey: ["migrations", migrationId, "artifacts"],
    queryFn: () => listMigrationArtifacts(migrationId),
    enabled: Boolean(migrationId),
    retry: false,
  });

  useEffect(() => {
    const items = artifactsQuery.data?.items;
    if (items && items.length > 0 && !items.some((a) => a.id === selectedArtifactId)) {
      const preferred = items.find((a) => a.artifact_type === "JAVA_SERVICE") ?? items[0];
      setSelectedArtifactId(preferred.id);
    }
  }, [artifactsQuery.data, selectedArtifactId]);

  const sourcesQuery = useQuery({
    queryKey: ["projects", projectId, "sources"],
    queryFn: () => listProjectSources(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });

  useEffect(() => {
    const items = sourcesQuery.data;
    if (items && items.length > 0 && !items.some((s) => s.id === selectedSourceId)) {
      const prog = items.find((s) => s.classification === "PROGRAM") ?? items[0];
      setSelectedSourceId(prog.id);
    }
  }, [sourcesQuery.data, selectedSourceId]);

  const cobolContentQuery = useQuery({
    queryKey: ["projects", projectId, "source", selectedSourceId],
    queryFn: () => getSourceFileContent(projectId, selectedSourceId!),
    enabled: Boolean(projectId && selectedSourceId),
    retry: false,
  });

  const javaContentQuery = useQuery({
    queryKey: ["migrations", migrationId, "artifact", selectedArtifactId],
    queryFn: () => getMigrationArtifactContent(migrationId, selectedArtifactId!),
    enabled: Boolean(migrationId && selectedArtifactId),
    retry: false,
  });

  const traceabilityQuery = useQuery({
    queryKey: ["migrations", migrationId, "traceability"],
    queryFn: () => getMigrationTraceability(migrationId),
    enabled: Boolean(migrationId && (activeTab === "traceability" || activeTab === "diagnostics")),
    retry: false,
  });

  const runMutation = useMutation({
    mutationFn: () => triggerMigration(projectId, enableAiPlanner),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "migrations"] });
      setMigrationId(res.migration_id);
      setSelectedArtifactId(null);
      notify({
        title: `Migration ${res.version_tag} generated`,
        message: `State=${res.lifecycle_state}, Compilation=${res.compilation_status}`,
        tone: "info",
      });
    },
    onError: (err) => {
      notify({ title: "Migration failed", message: (err as Error).message, tone: "error" });
    },
  });

  const revalidateMutation = useMutation({
    mutationFn: () => revalidateMigration(migrationId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["migrations", migrationId] });
      notify({ title: "Validation & compilation check updated", tone: "info" });
    },
  });

  const approveMutation = useMutation({
    mutationFn: () => approveMigration(migrationId, { reviewer: "architect", comment: reviewComment || undefined }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["migrations", migrationId] });
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "migrations"] });
      notify({ title: "Migration approved", tone: "success" });
    },
    onError: (err) => notify({ title: "Approval blocked", message: (err as Error).message, tone: "error" }),
  });

  const rejectMutation = useMutation({
    mutationFn: () => rejectMigration(migrationId, { reviewer: "architect", comment: reviewComment || undefined }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["migrations", migrationId] });
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "migrations"] });
      notify({ title: "Migration rejected", tone: "warning" });
    },
  });

  const handleSelectTrace = (entry: MigrationTraceabilityEntry) => {
    const srcMatch = sourcesQuery.data?.find((s) => s.relative_path === entry.original_file);
    const artMatch = artifactsQuery.data?.items.find((a) => a.relative_path === entry.generated_file);
    if (srcMatch) setSelectedSourceId(srcMatch.id);
    if (artMatch) setSelectedArtifactId(artMatch.id);
    setCobolHighlightLine(entry.original_start_line);
    setJavaHighlightRange({ start: entry.target_start_line, end: entry.target_end_line });
    setActiveTab("comparison");
  };

  const detail = detailQuery.data;
  const dbNotConfigured =
    (projectsQuery.error instanceof ApiRequestError && projectsQuery.error.status === 503) ||
    sysInfo?.database.status === "not_configured";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            M4 Java 21 Codegen &amp; Version Lineage
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
            Migration Workspace
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Deterministic &amp; AI-assisted COBOL-to-Java 21 Maven generation with distinct lifecycle gates and traceability.
          </p>
        </div>
        {detail && (
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge label={`GENERATED: ${detail.version_tag}`} variant="info" />
            <StatusBadge
              label={`VALIDATION: ${detail.validation_status}`}
              variant={
                detail.validation_status === "PASSED"
                  ? "success"
                  : detail.validation_status === "REQUIRES_REVIEW"
                    ? "warning"
                    : "danger"
              }
            />
            <StatusBadge
              label={`COMPILE: ${detail.compilation_status}`}
              variant={
                detail.compilation_status === "COMPILED"
                  ? "success"
                  : detail.compilation_status === "TOOLING_UNAVAILABLE"
                    ? "warning"
                    : "danger"
              }
            />
            <StatusBadge label={`VERIFIED: ${detail.verification_status}`} variant="neutral" />
            <StatusBadge
              label={`APPROVAL: ${detail.approval_status}`}
              variant={
                detail.approval_status === "APPROVED"
                  ? "success"
                  : detail.approval_status === "REJECTED"
                    ? "danger"
                    : "warning"
              }
            />
          </div>
        )}
      </div>

      {dbNotConfigured && (
        <ErrorBanner
          title="PostgreSQL Persistence Not Configured"
          message="Configure DATABASE_URL and run 'alembic upgrade head' before running COBOL-to-Java migrations."
          onRetry={() => void projectsQuery.refetch()}
        />
      )}

      <Panel
        title="Migration Control"
        description="Generate a versioned Java 21 Maven project from analyzed COBOL IR & extracted Business Rules"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            {projectsQuery.data && projectsQuery.data.length > 0 && (
              <select
                aria-label="Select Project"
                value={projectId}
                onChange={(e) => {
                  setProjectId(e.target.value);
                  setMigrationId("");
                  setSearchParams({ projectId: e.target.value });
                }}
                className="rounded-md border border-border bg-canvas px-3 py-1.5 text-ink-primary"
              >
                {projectsQuery.data.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.status})
                  </option>
                ))}
              </select>
            )}

            {migrationsQuery.data && migrationsQuery.data.length > 0 && (
              <select
                aria-label="Select Migration Version"
                value={migrationId}
                onChange={(e) => setMigrationId(e.target.value)}
                className="rounded-md border border-border bg-canvas px-3 py-1.5 font-mono text-ink-primary"
              >
                {migrationsQuery.data.map((m) => (
                  <option key={m.migration_id} value={m.migration_id}>
                    {m.version_tag} — {m.lifecycle_state} ({m.approval_status})
                  </option>
                ))}
              </select>
            )}

            <label className="flex items-center gap-2 text-ink-secondary">
              <input
                type="checkbox"
                checked={enableAiPlanner}
                onChange={(e) => setEnableAiPlanner(e.target.checked)}
                className="rounded border-border bg-canvas"
              />
              <span>AI Planner Enrichment (when configured)</span>
            </label>
          </div>

          <button
            type="button"
            disabled={!projectId || runMutation.isPending || dbNotConfigured}
            onClick={() => runMutation.mutate()}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
          >
            <Play className="h-3.5 w-3.5" />
            {runMutation.isPending ? "Generating Java 21..." : "Generate Java Migration"}
          </button>
        </div>
      </Panel>

      {migrationsQuery.data && migrationsQuery.data.length > 0 && (
        <div className="rounded-lg border border-border bg-surface p-3">
          <div className="mb-2 flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-ink-muted">
            <span>Immutable Migration Version Timeline ({migrationsQuery.data.length})</span>
            <span className="font-mono">Click any version snapshot to inspect</span>
          </div>
          <div className="flex items-stretch gap-2 overflow-x-auto pb-1">
            {migrationsQuery.data.map((m, idx) => {
              const selected = m.migration_id === migrationId;
              return (
                <button
                  key={m.migration_id}
                  type="button"
                  onClick={() => setMigrationId(m.migration_id)}
                  className={`min-w-[180px] shrink-0 rounded-md border p-2.5 text-left transition ${
                    selected
                      ? "border-accent bg-accent-subtle"
                      : "border-border bg-canvas/50 hover:border-border-strong"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-ink-primary tabular-nums">
                      {m.version_tag}
                    </span>
                    <span className="font-mono text-[10px] text-ink-muted tabular-nums">
                      #{idx + 1}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-1 font-mono text-[10px] text-ink-secondary">
                    <span>{m.compilation_status}</span>
                    <span>&middot;</span>
                    <span>{m.verification_status}</span>
                  </div>
                  <div className="mt-1 font-mono text-[10px] text-ink-muted">
                    Approval: {m.approval_status}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {detail ? (
        <>
          <Panel
            title={`Migration ${detail.version_tag} Workspace`}
            description={`Output dir: ${detail.output_dir}`}
            actions={
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    ["comparison", "Side-by-Side"],
                    ["plan", "Migration Plan"],
                    ["traceability", "Traceability"],
                    ["diagnostics", "Warnings & Compilation"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setActiveTab(key)}
                    className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                      activeTab === key
                        ? "border-accent/50 bg-accent-subtle text-ink-primary"
                        : "border-border bg-canvas/50 text-ink-secondary"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            }
          >
            {activeTab === "comparison" && (
              <SideBySideViewer
                cobolFile={cobolContentQuery.data ?? null}
                cobolHighlightLine={cobolHighlightLine}
                artifacts={artifactsQuery.data?.items ?? []}
                selectedArtifactId={selectedArtifactId}
                onSelectArtifact={(id) => {
                  setSelectedArtifactId(id);
                  setJavaHighlightRange(null);
                }}
                javaFile={javaContentQuery.data ?? null}
                javaHighlightRange={javaHighlightRange}
              />
            )}

            {activeTab === "plan" &&
              (planQuery.isLoading ? (
                <LoadingState label="Loading migration plan..." />
              ) : planQuery.data ? (
                <MigrationPlanPanel plan={planQuery.data} />
              ) : null)}

            {activeTab === "traceability" &&
              (traceabilityQuery.isLoading ? (
                <LoadingState label="Loading bidirectional traceability..." />
              ) : traceabilityQuery.data ? (
                <TraceabilityPanel entries={traceabilityQuery.data.items} onSelectTrace={handleSelectTrace} />
              ) : null)}

            {activeTab === "diagnostics" && (
              <div className="space-y-4 text-xs">
                <div className="rounded-md border border-border bg-canvas/60 p-3">
                  <div className="font-medium text-ink-primary">
                    Compilation Status: {detail.compilation.status}
                  </div>
                  <p className="mt-1 text-ink-secondary">{detail.compilation.detail}</p>
                </div>

                {detail.report.warnings.length > 0 && (
                  <div className="rounded-md border border-warning/40 bg-warning/10 p-3">
                    <div className="flex items-center gap-1.5 font-medium text-warning">
                      <AlertTriangle className="h-3.5 w-3.5" /> Migration Warnings ({detail.report.warnings.length})
                    </div>
                    <ul className="mt-1.5 space-y-1 text-[11px] text-ink-primary">
                      {detail.report.warnings.map((w) => (
                        <li key={w}>&bull; {w}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {detail.report.unsupported_constructs.length > 0 && (
                  <div className="rounded-md border border-danger/40 bg-danger/10 p-3">
                    <div className="font-medium text-danger">
                      Unsupported Constructs ({detail.report.unsupported_constructs.length})
                    </div>
                    <pre className="mt-1.5 overflow-x-auto font-mono text-[11px] text-ink-primary">
                      {JSON.stringify(detail.report.unsupported_constructs, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            )}
          </Panel>

          <Panel
            title="Human Review & Approval Gate"
            description="Generated code requires explicit architect approval; compilation and equivalence verification remain distinct states"
          >
            <div className="space-y-3 text-xs">
              <input
                type="text"
                value={reviewComment}
                onChange={(e) => setReviewComment(e.target.value)}
                placeholder="Review note recorded in audit ledger..."
                className="w-full rounded-md border border-border bg-canvas px-3 py-1.5 text-ink-primary placeholder:text-ink-muted"
              />
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={revalidateMutation.isPending}
                  onClick={() => revalidateMutation.mutate()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border-strong bg-surface-elevated px-3 py-1.5 font-medium text-ink-primary"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Re-Validate &amp; Compile
                </button>
                <button
                  type="button"
                  disabled={approveMutation.isPending || detail.validation_status !== "PASSED"}
                  onClick={() => approveMutation.mutate()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-verified/40 bg-verified/15 px-3 py-1.5 font-medium text-verified transition hover:bg-verified/25 disabled:opacity-40"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Approve Migration
                </button>
                <button
                  type="button"
                  disabled={rejectMutation.isPending}
                  onClick={() => rejectMutation.mutate()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-danger/40 bg-danger/15 px-3 py-1.5 font-medium text-danger transition hover:bg-danger/25 disabled:opacity-40"
                >
                  <XCircle className="h-3.5 w-3.5" /> Reject
                </button>
              </div>
            </div>
          </Panel>
        </>
      ) : (
        <Panel title="Migration Output">
          <EmptyState
            icon={Play}
            title="No Migration Generated Yet"
            description="Analyze a COBOL project first, then click Generate Java Migration to produce a versioned Java 21 Maven bundle."
          />
        </Panel>
      )}
    </div>
  );
}
