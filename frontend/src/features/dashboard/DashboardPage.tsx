import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FolderPlus,
  GitBranch,
  GitCompare,
  Layers,
  ShieldAlert,
  TerminalSquare,
} from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { LifecycleStateStrip } from "../../components/ui/LifecycleStateStrip";
import { PageHeader } from "../../components/ui/PageHeader";
import { Progress } from "../../components/ui/progress";
import { StatusBadge, type BadgeVariant } from "../../components/ui/StatusBadge";
import { useHealthQuery, useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { useWorkspace } from "../../hooks/useWorkspace";
import { listProjectSources, listProjects } from "../../services/analysisService";
import { fetchAuditEvents } from "../../services/auditService";
import { listProjectMigrations } from "../../services/migrationService";
import { listMigrationRepairs } from "../../services/repairService";
import { listBusinessRules } from "../../services/rulesService";
import { listMigrationVerifications } from "../../services/verificationService";
import { formatUtcTimestamp } from "../../utils/format";

function verdictVariant(verdict: string | undefined): BadgeVariant {
  if (verdict === "VERIFIED_EQUIVALENT") return "success";
  if (verdict === "FAILED_EQUIVALENCE") return "danger";
  if (
    verdict === "PASSED_WITH_COVERAGE_GAPS" ||
    verdict === "INCONCLUSIVE" ||
    verdict === "TOOLING_UNAVAILABLE"
  ) {
    return "warning";
  }
  return "neutral";
}

export function DashboardPage() {
  const healthQuery = useHealthQuery();
  const infoQuery = useSystemInfoQuery();
  const { activeProjectId, setActiveProjectId } = useWorkspace();

  const dbStatus = healthQuery.data?.database.status;
  const dbConnected = dbStatus === "connected";

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
    enabled: dbConnected,
    retry: false,
  });

  const projects = Array.isArray(projectsQuery.data) ? projectsQuery.data : [];
  const selectedProject =
    projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;
  const effectiveProjectId = selectedProject?.id ?? "";

  const sourcesQuery = useQuery({
    queryKey: ["projects", effectiveProjectId, "sources"],
    queryFn: () => listProjectSources(effectiveProjectId),
    enabled: Boolean(effectiveProjectId),
    retry: false,
  });

  const rulesQuery = useQuery({
    queryKey: ["projects", effectiveProjectId, "rules", "overview"],
    queryFn: () => listBusinessRules(effectiveProjectId, { limit: 100 }),
    enabled: Boolean(effectiveProjectId),
    retry: false,
  });

  const migrationsQuery = useQuery({
    queryKey: ["projects", effectiveProjectId, "migrations"],
    queryFn: () => listProjectMigrations(effectiveProjectId),
    enabled: Boolean(effectiveProjectId),
    retry: false,
  });

  const migrations = Array.isArray(migrationsQuery.data) ? migrationsQuery.data : [];
  const latestMigration = migrations[0] ?? null;

  const verificationsQuery = useQuery({
    queryKey: ["migrations", latestMigration?.migration_id ?? "", "verifications"],
    queryFn: () => listMigrationVerifications(latestMigration!.migration_id),
    enabled: Boolean(latestMigration?.migration_id),
    retry: false,
  });

  const repairsQuery = useQuery({
    queryKey: ["migrations", latestMigration?.migration_id ?? "", "repairs"],
    queryFn: () => listMigrationRepairs(latestMigration!.migration_id),
    enabled: Boolean(latestMigration?.migration_id),
    retry: false,
  });

  const auditQuery = useQuery({
    queryKey: ["audit", "events", "dashboard", effectiveProjectId],
    queryFn: () =>
      fetchAuditEvents({
        project_id: effectiveProjectId || undefined,
        limit: 8,
      }),
    enabled: dbConnected,
    retry: false,
  });

  const sources = Array.isArray(sourcesQuery.data) ? sourcesQuery.data : [];
  const rulesItems = Array.isArray(rulesQuery.data?.items) ? rulesQuery.data.items : [];
  const rulesTotal = rulesQuery.data?.total ?? rulesItems.length;
  const verRuns = Array.isArray(verificationsQuery.data?.runs)
    ? verificationsQuery.data.runs
    : [];
  const latestVer = verRuns[0] ?? null;
  const repairs = Array.isArray(repairsQuery.data) ? repairsQuery.data : [];
  const auditEvents = Array.isArray(auditQuery.data?.items) ? auditQuery.data.items : [];

  const pendingRuleReviews = rulesItems.filter(
    (r) => r.validation_status === "EXTRACTED" || r.validation_status === "REQUIRES_REVIEW",
  ).length;
  const pendingRepairApprovals = repairs.filter((r) => r.status === "PATCH_PROPOSED").length;
  const pendingMigApproval =
    latestMigration &&
    ["PENDING_APPROVAL", "PENDING_REVIEW", "REQUIRES_REVIEW"].includes(
      latestMigration.approval_status,
    )
      ? 1
      : 0;
  const totalPendingActions = pendingRuleReviews + pendingRepairApprovals + pendingMigApproval;

  const lifecycleStates: string[] = [];
  if (latestMigration) {
    lifecycleStates.push("GENERATED");
    if (latestMigration.validation_status === "PASSED") lifecycleStates.push("VALIDATED");
    if (latestMigration.compilation_status === "COMPILED") lifecycleStates.push("COMPILED");
    if (latestMigration.compilation_status === "TOOLING_UNAVAILABLE") {
      lifecycleStates.push("TOOLING_UNAVAILABLE");
    }
    if (latestVer) {
      if (
        latestVer.verdict === "VERIFIED_EQUIVALENT" ||
        latestVer.verdict === "PASSED_WITH_COVERAGE_GAPS"
      ) {
        lifecycleStates.push("VERIFIED");
      } else if (latestVer.verdict === "TOOLING_UNAVAILABLE") {
        lifecycleStates.push("TOOLING_UNAVAILABLE");
      }
    } else {
      lifecycleStates.push("NOT_VERIFIED");
    }
    if (latestMigration.approval_status === "REQUIRES_REVIEW") {
      lifecycleStates.push("REQUIRES_REVIEW");
    }
    if (latestMigration.approval_status === "APPROVED") lifecycleStates.push("APPROVED");
    if (latestMigration.approval_status === "REJECTED") lifecycleStates.push("REJECTED");
  }

  const pipelineStages = [
    {
      idx: "01",
      label: "Ingest Sources",
      metric: selectedProject ? `${sources.length} file(s)` : "—",
      done: sources.length > 0,
      to: effectiveProjectId ? `/studio?projectId=${effectiveProjectId}` : "/projects",
    },
    {
      idx: "02",
      label: "COBOL IR & AST",
      metric: selectedProject ? selectedProject.status : "—",
      done: Boolean(selectedProject && selectedProject.status !== "CREATED"),
      to: effectiveProjectId ? `/analysis?projectId=${effectiveProjectId}` : "/analysis",
    },
    {
      idx: "03",
      label: "Rules & Deps",
      metric: effectiveProjectId ? `${rulesTotal} rule(s)` : "—",
      done: rulesTotal > 0,
      to: effectiveProjectId ? `/rules?projectId=${effectiveProjectId}` : "/rules",
    },
    {
      idx: "04",
      label: "Java 21 Build",
      metric: latestMigration
        ? `${latestMigration.version_tag} · ${latestMigration.compilation_status}`
        : "Not generated",
      done: latestMigration?.compilation_status === "COMPILED",
      to: effectiveProjectId ? `/migration?projectId=${effectiveProjectId}` : "/migration",
    },
    {
      idx: "05",
      label: "Equivalence Lab",
      metric: latestVer
        ? `${latestVer.passed_cases}/${latestVer.cases_executed} verified`
        : "NOT_VERIFIED",
      done: Boolean(latestVer && latestVer.failed_cases === 0 && latestVer.cases_executed > 0),
      to: effectiveProjectId ? `/verification?projectId=${effectiveProjectId}` : "/verification",
    },
    {
      idx: "06",
      label: "Approval & Evidence",
      metric: latestMigration?.approval_status ?? "PENDING",
      done: latestMigration?.approval_status === "APPROVED",
      to: effectiveProjectId ? `/evidence?projectId=${effectiveProjectId}` : "/evidence",
    },
  ];

  const completedStages = pipelineStages.filter((s) => s.done).length;
  const verTotal = latestVer?.cases_executed ?? 0;
  const passPct = verTotal > 0 ? Math.round(((latestVer?.passed_cases ?? 0) / verTotal) * 100) : 0;
  const failPct = verTotal > 0 ? Math.round(((latestVer?.failed_cases ?? 0) / verTotal) * 100) : 0;

  return (
    <div className="space-y-7 pb-6">
      <PageHeader
        kicker="Command Center · Modernize with evidence"
        title="Platform Overview"
        metadata={
          <>
            <span>
              <strong className="font-mono tabular-nums text-ink-primary">
                {dbConnected ? projects.length : "—"}
              </strong>{" "}
              workspace(s)
            </span>
            <span className="text-border-strong">/</span>
            <span>
              Schema:{" "}
              <code className="font-mono text-ink-primary">
                {(infoQuery.data?.schema_status?.current_heads ?? []).join(", ") ||
                  (dbConnected ? "connected" : "unconfigured")}
              </code>
            </span>
            {healthQuery.data && (
              <>
                <span className="text-border-strong">/</span>
                <span className="font-mono text-[11px] text-ink-muted tabular-nums">
                  Probe {formatUtcTimestamp(healthQuery.data.timestamp)}
                </span>
              </>
            )}
          </>
        }
        actions={
          <>
            {projects.length > 1 && (
              <select
                aria-label="Command center project selector"
                value={effectiveProjectId}
                onChange={(e) => setActiveProjectId(e.target.value)}
                className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs font-medium text-ink-primary focus:border-accent focus:outline-none"
              >
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            )}
            <Link
              to="/projects"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border-strong bg-surface px-3 text-xs font-medium text-ink-primary transition hover:bg-surface-elevated"
            >
              <FolderPlus className="h-3.5 w-3.5 text-ink-secondary" />
              New Workspace
            </Link>
            <Link
              to={effectiveProjectId ? `/studio?projectId=${effectiveProjectId}` : "/studio"}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 text-xs font-semibold text-accent-ink transition hover:brightness-95"
            >
              <TerminalSquare className="h-3.5 w-3.5" />
              Open Migration Studio
            </Link>
          </>
        }
      />

      {(healthQuery.isError || infoQuery.isError) && (
        <ErrorBanner
          title="Backend Control Plane Unreachable"
          message={
            (healthQuery.error as Error | undefined)?.message ||
            (infoQuery.error as Error | undefined)?.message ||
            "Verify the FastAPI server is running cleanly."
          }
          onRetry={() => {
            void healthQuery.refetch();
            void infoQuery.refetch();
          }}
        />
      )}

      {/* Modernization Pipeline Progression Rail */}
      {selectedProject ? (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold tracking-tight text-ink-primary">
                Modernization Pipeline — {selectedProject.name}
              </h2>
              <div className="mt-1 flex flex-wrap items-center gap-2.5 text-xs text-ink-muted">
                <span>
                  <span className="font-mono tabular-nums text-ink-secondary">{completedStages}/6</span>{" "}
                  engineering gates complete
                </span>
                <Progress
                  value={(completedStages / 6) * 100}
                  aria-label="Modernization gate completion"
                  className="h-1.5 w-24"
                  indicatorClassName="bg-verified"
                />
                <span>· Compilation and differential equivalence remain strictly separated.</span>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <LifecycleStateStrip activeStates={lifecycleStates} compact />
              <Link
                to={`/traceability?projectId=${effectiveProjectId}`}
                className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
              >
                Provenance Graph <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-2 lg:grid-cols-6">
            {pipelineStages.map((stage) => (
              <Link
                key={stage.idx}
                to={stage.to}
                className="group flex flex-col justify-between bg-surface p-3.5 transition hover:bg-surface-elevated"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] text-ink-muted tabular-nums">
                    STAGE {stage.idx}
                  </span>
                  <span
                    className={`h-2 w-2 rounded-full ${
                      stage.done ? "bg-verified" : "bg-border-strong"
                    }`}
                  />
                </div>
                <div className="mt-2.5">
                  <div className="text-xs font-medium text-ink-primary group-hover:text-accent">
                    {stage.label}
                  </div>
                  <div className="mt-1 truncate font-mono text-[11px] text-ink-secondary tabular-nums">
                    {stage.metric}
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </section>
      ) : (
        <section className="rounded-md border border-border bg-surface p-6">
          {projectsQuery.isLoading ? (
            <LoadingState label="Querying workspaces..." />
          ) : (
            <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
              <div className="max-w-2xl space-y-1.5">
                <div className="font-mono text-[11px] uppercase tracking-[0.08em] text-accent">
                  Workspace Onboarding
                </div>
                <h2 className="text-base font-semibold tracking-tight text-ink-primary">
                  {dbConnected
                    ? "Initialize a COBOL Modernization Workspace"
                    : "Database Persistence Required"}
                </h2>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  {dbConnected
                    ? "Ingest fixed- or free-format COBOL programs and copybooks to construct a Canonical IR graph, extract deterministic rules, generate BigDecimal Java 21 services, and execute differential verification inside isolated Docker runners."
                    : "PostgreSQL is not currently reachable. Configure DATABASE_URL and run Alembic migrations to persist workspaces, verification runs, and audit logs."}
                </p>
              </div>
              {dbConnected && (
                <div className="flex shrink-0 flex-wrap items-center gap-2.5">
                  <Link
                    to="/projects"
                    className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 text-xs font-semibold text-accent-ink hover:brightness-95"
                  >
                    <FolderPlus className="h-3.5 w-3.5" />
                    Create First Project
                  </Link>
                  <Link
                    to="/studio"
                    className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border-strong bg-surface-elevated px-3.5 text-xs font-medium text-ink-primary"
                  >
                    Open Studio
                  </Link>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* Asymmetric Command Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-7">
          <section className="space-y-2.5">
            <div className="flex items-center justify-between border-b border-border pb-2">
              <div className="flex items-center gap-2">
                <GitCompare className="h-4 w-4 text-accent" />
                <h2 className="text-sm font-semibold text-ink-primary">
                  Differential Verification Observability
                </h2>
              </div>
              {latestVer && (
                <StatusBadge
                  label={latestVer.verdict}
                  variant={verdictVariant(latestVer.verdict)}
                  dot
                />
              )}
            </div>

            {latestVer ? (
              <div className="space-y-3.5 rounded-md border border-border bg-surface p-4">
                <div className="flex flex-wrap items-baseline justify-between gap-4">
                  <div>
                    <div className="font-mono text-[11px] text-ink-muted">
                      Verification Run v{latestVer.version_number} &middot; {latestVer.claim_scope}
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-baseline gap-4 font-mono tabular-nums">
                      <span className="text-2xl font-semibold text-ink-primary">
                        {latestVer.passed_cases}/{latestVer.cases_executed} Pass
                      </span>
                      <span className="text-xs text-danger">
                        {latestVer.failed_cases} failed
                      </span>
                      <span className="text-xs text-warning">
                        {latestVer.inconclusive_cases} inconclusive
                      </span>
                      <span className="text-xs text-ink-secondary">
                        {latestVer.business_rule_coverage_pct.toFixed(0)}% rule coverage
                      </span>
                    </div>
                  </div>
                  <Link
                    to={`/verification?projectId=${effectiveProjectId}`}
                    className="text-xs font-medium text-accent hover:underline"
                  >
                    Inspect Side-by-Side Diff &rarr;
                  </Link>
                </div>

                <div className="space-y-1.5">
                  <div className="flex h-2 w-full overflow-hidden rounded-sm bg-surface-elevated">
                    {passPct > 0 && (
                      <div style={{ width: `${passPct}%` }} className="bg-verified" />
                    )}
                    {failPct > 0 && (
                      <div style={{ width: `${failPct}%` }} className="bg-danger" />
                    )}
                  </div>
                  {latestVer.failed_cases > 0 && (
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs">
                      <span className="inline-flex items-center gap-1.5 text-danger">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        Observable mismatch detected between COBOL baseline and Java 21 output.
                      </span>
                      <Link
                        to={`/failures?projectId=${effectiveProjectId}`}
                        className="font-medium text-ink-primary hover:text-accent"
                      >
                        Investigate RCA &rarr;
                      </Link>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="rounded-md border border-border bg-surface px-4 py-3.5 text-xs text-ink-muted">
                No COBOL vs Java differential executions recorded for this workspace yet. Run Verification Lab after compiling a Java 21 bundle.
              </div>
            )}
          </section>

          <section className="space-y-2.5">
            <div className="flex items-center justify-between border-b border-border pb-2">
              <h2 className="text-sm font-semibold text-ink-primary">
                Review &amp; Approval Queue
              </h2>
              <StatusBadge
                label={`${totalPendingActions} open`}
                variant={totalPendingActions > 0 ? "warning" : "success"}
              />
            </div>

            {totalPendingActions === 0 ? (
              <div className="flex items-center gap-2.5 rounded-md border border-border bg-surface px-4 py-3 text-xs text-ink-secondary">
                <CheckCircle2 className="h-4 w-4 text-verified" />
                <span>All extracted rules, migration versions, and repair proposals are reviewed.</span>
              </div>
            ) : (
              <div className="divide-y divide-border rounded-md border border-border bg-surface text-xs">
                {pendingRepairApprovals > 0 && (
                  <Link
                    to={`/repairs?projectId=${effectiveProjectId}`}
                    className="flex items-center justify-between px-4 py-3 transition hover:bg-surface-elevated"
                  >
                    <div>
                      <div className="font-medium text-ink-primary">
                        {pendingRepairApprovals} Self-Healing Patch Proposal(s) Awaiting Approval
                      </div>
                      <div className="text-[11px] text-ink-muted">
                        Independent reviewer sign-off required before creating next immutable Java version
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-ink-muted" />
                  </Link>
                )}
                {pendingMigApproval > 0 && (
                  <Link
                    to={`/migration?projectId=${effectiveProjectId}`}
                    className="flex items-center justify-between px-4 py-3 transition hover:bg-surface-elevated"
                  >
                    <div>
                      <div className="flex items-center gap-2 font-medium text-ink-primary">
                        <span>Migration {latestMigration?.version_tag} Awaiting Review</span>
                        <StatusBadge
                          label={latestMigration?.approval_status ?? "PENDING"}
                          variant={
                            latestMigration?.approval_status === "REQUIRES_REVIEW"
                              ? "danger"
                              : "warning"
                          }
                        />
                      </div>
                      <div className="mt-0.5 text-[11px] text-ink-muted">
                        {latestMigration?.approval_status === "REQUIRES_REVIEW"
                          ? "Unsupported condition or construct stub flagged by codegen — inspect before sign-off"
                          : "Inspect generated BigDecimal services and approve or reject"}
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-ink-muted" />
                  </Link>
                )}
                {pendingRuleReviews > 0 && (
                  <Link
                    to={`/rules?projectId=${effectiveProjectId}`}
                    className="flex items-center justify-between px-4 py-3 transition hover:bg-surface-elevated"
                  >
                    <div>
                      <div className="font-medium text-ink-primary">
                        {pendingRuleReviews} Business Rule(s) Unvalidated
                      </div>
                      <div className="text-[11px] text-ink-muted">
                        Confirm deterministic rule definitions against original COBOL spans
                      </div>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-ink-muted" />
                  </Link>
                )}
              </div>
            )}
          </section>

          {projects.length > 0 && (
            <section className="space-y-2.5">
              <div className="flex items-center justify-between border-b border-border pb-2">
                <h2 className="text-sm font-semibold text-ink-primary">
                  Recent Workspaces
                </h2>
                <Link to="/projects" className="text-xs font-medium text-accent hover:underline">
                  View Explorer &rarr;
                </Link>
              </div>
              <div className="overflow-hidden rounded-md border border-border bg-surface">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="border-b border-border bg-surface-subtle font-mono text-[10.5px] uppercase text-ink-muted">
                    <tr>
                      <th className="px-3.5 py-2">Workspace</th>
                      <th className="px-3.5 py-2">Stage</th>
                      <th className="px-3.5 py-2 text-right">Files</th>
                      <th className="px-3.5 py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {projects.slice(0, 4).map((p) => (
                      <tr key={p.id} className="hover:bg-surface-elevated/50">
                        <td className="px-3.5 py-2 font-medium text-ink-primary">{p.name}</td>
                        <td className="px-3.5 py-2">
                          <StatusBadge label={p.status} variant="info" />
                        </td>
                        <td className="px-3.5 py-2 text-right font-mono tabular-nums text-ink-secondary">
                          {p.files_count}
                        </td>
                        <td className="px-3.5 py-2 text-right">
                          <button
                            type="button"
                            onClick={() => setActiveProjectId(p.id)}
                            className="font-mono text-[11px] text-accent hover:underline"
                          >
                            {p.id === effectiveProjectId ? "ACTIVE" : "SELECT"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>

        <div className="space-y-6 lg:col-span-5">
          <section className="space-y-2.5">
            <div className="flex items-center justify-between border-b border-border pb-2">
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-ink-muted" />
                <h2 className="text-sm font-semibold text-ink-primary">
                  Runtime &amp; Toolchain Readiness
                </h2>
              </div>
              <Link to="/settings" className="text-xs font-medium text-accent hover:underline">
                Environment
              </Link>
            </div>

            {infoQuery.data && (
              <dl className="divide-y divide-border rounded-md border border-border bg-surface px-4 text-xs">
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-ink-secondary">Control Plane</dt>
                  <dd className="font-mono text-ink-primary">
                    {infoQuery.data.service} v{infoQuery.data.version}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-ink-secondary">Docker Daemon</dt>
                  <dd>
                    <StatusBadge
                      label={infoQuery.data.tooling.docker_daemon_running ? "READY" : "UNAVAILABLE"}
                      variant={infoQuery.data.tooling.docker_daemon_running ? "success" : "warning"}
                      dot
                    />
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-ink-secondary">Verification Sandboxes</dt>
                  <dd>
                    <StatusBadge
                      label={
                        infoQuery.data.tooling.verification_tooling_available
                          ? "COBOL + JAVA 21"
                          : "UNAVAILABLE"
                      }
                      variant={
                        infoQuery.data.tooling.verification_tooling_available
                          ? "success"
                          : "warning"
                      }
                    />
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2.5">
                  <dt className="text-ink-secondary">AI Orchestrator</dt>
                  <dd className="font-mono text-ink-primary">
                    {infoQuery.data.llm.configured
                      ? `${infoQuery.data.llm.provider} (${infoQuery.data.llm.model ?? "ready"})`
                      : "Deterministic Only"}
                  </dd>
                </div>
              </dl>
            )}

            {infoQuery.data && !infoQuery.data.tooling.docker_daemon_running && (
              <div className="flex items-start gap-2 rounded-md border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 text-[11px] text-warning">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>
                  Docker execution daemon is offline; verification runs report TOOLING_UNAVAILABLE instead of claiming equivalence.
                </span>
              </div>
            )}
          </section>

          <section className="space-y-2.5">
            <div className="flex items-center justify-between border-b border-border pb-2">
              <div className="flex items-center gap-2">
                <GitBranch className="h-4 w-4 text-ink-muted" />
                <h2 className="text-sm font-semibold text-ink-primary">
                  Recent Audit Ledger
                </h2>
              </div>
              <Link to="/audit" className="text-xs font-medium text-accent hover:underline">
                Inspect All
              </Link>
            </div>

            {auditEvents.length === 0 ? (
              <div className="rounded-md border border-border bg-surface px-4 py-4 text-xs text-ink-muted">
                No audit ledger events recorded yet. Actions append SHA-256 hash-chained records here.
              </div>
            ) : (
              <div className="divide-y divide-border rounded-md border border-border bg-surface text-xs">
                {auditEvents.slice(0, 6).map((ev) => (
                  <div
                    key={ev.event_id}
                    className="flex items-center justify-between gap-3 px-4 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-mono font-medium text-ink-primary">
                        {ev.event_type}
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] text-ink-muted tabular-nums">
                        {ev.actor_role ?? "SYSTEM"} &middot; #{ev.sequence_number} &middot;{" "}
                        {formatUtcTimestamp(ev.created_at)}
                      </div>
                    </div>
                    <StatusBadge
                      label={ev.outcome}
                      variant={
                        ev.outcome === "DENIED" || ev.outcome === "FAILED"
                          ? "danger"
                          : "success"
                      }
                    />
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
