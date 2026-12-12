import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckSquare, Play, RefreshCw, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Panel } from "../../components/ui/Panel";
import { Progress } from "../../components/ui/progress";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { Alert, AlertDescription, AlertTitle } from "../../components/ui/alert";
import { useNotifications } from "../../hooks/useNotifications";
import { listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import { listProjectMigrations } from "../../services/migrationService";
import {
  getVerificationDetail,
  getVerificationPreflight,
  listMigrationVerifications,
  listVerificationComparisons,
  listVerificationFailures,
  listVerificationTests,
  rerunVerification,
  triggerVerification,
} from "../../services/verificationService";
import { DiagnosisPanel } from "./components/DiagnosisPanel";
import { ExecutionComparisonPanel } from "./components/ExecutionComparisonPanel";
import { TestExplorerPanel } from "./components/TestExplorerPanel";
import { VerificationReportPanel } from "./components/VerificationReportPanel";

type VerificationTab = "comparison" | "tests" | "diagnosis" | "report";

function verdictBadgeVariant(verdict: string | undefined) {
  // Policy: NEVER show green when execution has not happened or gaps exist
  if (verdict === "VERIFIED_EQUIVALENT") return "success" as const;
  if (verdict === "FAILED_EQUIVALENCE") return "danger" as const;
  if (verdict === "RUNNING") return "info" as const;
  if (verdict === "PASSED_WITH_COVERAGE_GAPS" || verdict === "INCONCLUSIVE" || verdict === "TOOLING_UNAVAILABLE") {
    return "warning" as const;
  }
  return "neutral" as const;
}

export function VerificationPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();

  const [projectId, setProjectId] = useState(searchParams.get("projectId") ?? "");
  const [migrationId, setMigrationId] = useState("");
  const [verificationId, setVerificationId] = useState("");
  const [activeTab, setActiveTab] = useState<VerificationTab>("comparison");
  const [selectedTestCode, setSelectedTestCode] = useState<string | null>(null);
  const [outcomeFilter, setOutcomeFilter] = useState("ALL");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [invalidOnly, setInvalidOnly] = useState(false);

  const preflightQuery = useQuery({
    queryKey: ["verifications", "preflight"],
    queryFn: getVerificationPreflight,
    retry: false,
  });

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
    const runs = migrationsQuery.data ?? [];
    if (runs.length > 0 && !runs.some((r) => r.migration_id === migrationId)) {
      setMigrationId(runs[0].migration_id);
    } else if (runs.length === 0) {
      setMigrationId("");
    }
  }, [migrationsQuery.data, migrationId]);

  const verificationsQuery = useQuery({
    queryKey: ["migrations", migrationId, "verifications"],
    queryFn: () => listMigrationVerifications(migrationId),
    enabled: Boolean(migrationId),
    retry: false,
  });

  useEffect(() => {
    const runs = verificationsQuery.data?.runs ?? [];
    if (runs.length > 0 && !runs.some((r) => r.verification_id === verificationId)) {
      setVerificationId(runs[0].verification_id);
    } else if (runs.length === 0) {
      setVerificationId("");
    }
  }, [verificationsQuery.data, verificationId]);

  const detailQuery = useQuery({
    queryKey: ["verifications", verificationId, "detail"],
    queryFn: () => getVerificationDetail(verificationId),
    enabled: Boolean(verificationId),
    retry: false,
  });

  const testsQuery = useQuery({
    queryKey: ["verifications", verificationId, "tests", outcomeFilter, categoryFilter, invalidOnly],
    queryFn: () =>
      listVerificationTests(verificationId, {
        outcome: outcomeFilter,
        category: categoryFilter,
        invalidOnly,
      }),
    enabled: Boolean(verificationId),
    retry: false,
  });

  const comparisonsQuery = useQuery({
    queryKey: ["verifications", verificationId, "comparisons"],
    queryFn: () => listVerificationComparisons(verificationId),
    enabled: Boolean(verificationId),
    retry: false,
  });

  const failuresQuery = useQuery({
    queryKey: ["verifications", verificationId, "failures"],
    queryFn: () => listVerificationFailures(verificationId),
    enabled: Boolean(verificationId),
    retry: false,
  });

  const runMutation = useMutation({
    mutationFn: () => triggerVerification(migrationId),
    onSuccess: (created) => {
      notify({
        title: `Verification v${created.version_number} completed (${created.verdict})`,
        tone: created.verdict === "VERIFIED_EQUIVALENT" ? "success" : "info",
      });
      setVerificationId(created.verification_id);
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "verifications"] });
    },
    onError: (err) => {
      notify({
        title: "Verification failed",
        message: err instanceof ApiRequestError ? err.message : "Verification trigger failed",
        tone: "error",
      });
    },
  });

  const rerunMutation = useMutation({
    mutationFn: (onlyFailed: boolean) => rerunVerification(verificationId, onlyFailed),
    onSuccess: (created) => {
      notify({
        title: `Regression run v${created.version_number} recorded (${created.verdict})`,
        tone: "info",
      });
      setVerificationId(created.verification_id);
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "verifications"] });
    },
    onError: (err) => {
      notify({
        title: "Regression rerun failed",
        message: err instanceof ApiRequestError ? err.message : "Regression rerun failed",
        tone: "error",
      });
    },
  });

  const detail = detailQuery.data;
  const activeVerdict = runMutation.isPending || rerunMutation.isPending ? "RUNNING" : detail?.verdict ?? "NOT_STARTED";
  const preflight = detail?.preflight ?? preflightQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            M5 Differential Equivalence Workbench
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
            Verification Center
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Sandboxed GnuCOBOL vs Java 21 differential execution, base-10 Decimal verification, and regression tracking.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge label={activeVerdict} variant={verdictBadgeVariant(activeVerdict)} dot />
          {detail && (
            <StatusBadge
              label={`Run v${detail.version_number} · ${detail.run_status}`}
              variant={detail.run_status === "TOOLING_UNAVAILABLE" ? "warning" : "neutral"}
            />
          )}
        </div>
      </div>

      {detail && detail.total_cases > 0 && (
        <div className="rounded-lg border border-border bg-surface p-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-medium text-ink-primary">Differential Outcome Distribution</span>
            <div className="flex items-center gap-4 font-mono text-[11px] tabular-nums">
              <span className="text-verified">{detail.passed_cases} passed</span>
              <span className="text-danger">{detail.failed_cases} failed</span>
              <span className="text-warning">
                {Math.max(0, detail.total_cases - detail.passed_cases - detail.failed_cases)} inconclusive
              </span>
              <span className="text-ink-muted">/ {detail.total_cases} total</span>
            </div>
          </div>
          <div className="flex h-2 w-full overflow-hidden rounded-full bg-canvas">
            <div
              className="bg-verified transition-all"
              style={{ width: `${(detail.passed_cases / detail.total_cases) * 100}%` }}
            />
            <div
              className="bg-danger transition-all"
              style={{ width: `${(detail.failed_cases / detail.total_cases) * 100}%` }}
            />
            <div
              className="bg-warning transition-all"
              style={{
                width: `${
                  (Math.max(0, detail.total_cases - detail.passed_cases - detail.failed_cases) /
                    detail.total_cases) *
                  100
                }%`,
              }}
            />
          </div>
        </div>
      )}

      {preflight && !preflight.sandbox_ready && (
        <Alert variant="warning">
          <ShieldAlert className="h-4 w-4 text-warning" />
          <AlertTitle className="text-xs text-warning">
            Sandbox Tooling Unavailable ({preflight.overall_status})
          </AlertTitle>
          <AlertDescription>
            Missing: {preflight.missing_tools.join(", ") || "Docker daemon"}. Differential test generation and reporting remain operational,
            but host execution is blocked for safety and real container runs are skipped.
          </AlertDescription>
        </Alert>
      )}

      <Panel title="Run Selection & Execution Controls" description="Select project and generated Java migration version">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <label className="flex flex-col gap-1 text-ink-muted">
              Project
              <select
                value={projectId}
                onChange={(e) => {
                  setProjectId(e.target.value);
                  setSearchParams({ projectId: e.target.value }, { replace: true });
                }}
                className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-ink-primary"
              >
                <option value="">Select project...</option>
                {(projectsQuery.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1 text-ink-muted">
              Migration Version
              <select
                value={migrationId}
                onChange={(e) => setMigrationId(e.target.value)}
                className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-ink-primary"
              >
                <option value="">Select migration...</option>
                {(migrationsQuery.data ?? []).map((m) => (
                  <option key={m.migration_id} value={m.migration_id}>
                    {m.version_tag} ({m.lifecycle_state})
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1 text-ink-muted">
              Verification History
              <select
                value={verificationId}
                onChange={(e) => setVerificationId(e.target.value)}
                className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-ink-primary"
              >
                <option value="">No run selected...</option>
                {(verificationsQuery.data?.runs ?? []).map((vr) => (
                  <option key={vr.verification_id} value={vr.verification_id}>
                    v{vr.version_number} — {vr.verdict} ({vr.passed_cases}/{vr.total_cases})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={!migrationId || runMutation.isPending}
              onClick={() => runMutation.mutate()}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 text-xs font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {runMutation.isPending ? "Running..." : "Run Verification"}
            </button>

            {verificationId && (
              <button
                type="button"
                disabled={rerunMutation.isPending}
                onClick={() => rerunMutation.mutate(false)}
                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong disabled:opacity-50"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Regression Rerun
              </button>
            )}
          </div>
        </div>
      </Panel>

      {(runMutation.isError || detailQuery.isError) && (
        <ErrorBanner
          title="Verification Error"
          message="Failed to load or run equivalence verification."
        />
      )}

      {detailQuery.isLoading ? (
        <LoadingState label="Loading equivalence verification metrics..." />
      ) : !detail ? (
        <Panel title="Equivalence Overview" description="Generate test suite and compare observable COBOL vs Java behavior">
          <EmptyState
            icon={CheckSquare}
            title="No Verification Runs Yet"
            description="Trigger Differential Verification on a migrated project to generate boundary tests, run COBOL vs Java inside isolated containers, and audit equivalence."
          />
        </Panel>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            <div className="rounded-lg border border-border bg-surface p-4 text-xs">
              <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">Total Cases</div>
              <div className="mt-1 font-mono text-xl font-semibold text-ink-primary tabular-nums">{detail.total_cases}</div>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-xs">
              <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">Passed</div>
              <div className="mt-1 font-mono text-xl font-semibold text-verified tabular-nums">{detail.passed_cases}</div>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-xs">
              <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">Failed</div>
              <div className="mt-1 font-mono text-xl font-semibold text-danger tabular-nums">{detail.failed_cases}</div>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-xs">
              <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">Inconclusive</div>
              <div className="mt-1 font-mono text-xl font-semibold text-warning tabular-nums">{detail.inconclusive_cases}</div>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-xs">
              <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">Rule Coverage</div>
              <div className="mt-1 font-mono text-xl font-semibold text-ink-primary tabular-nums">
                {detail.business_rule_coverage_pct.toFixed(1)}%
              </div>
              <Progress
                value={detail.business_rule_coverage_pct}
                aria-label="Business rule test coverage"
                className="mt-2 h-1.5"
                indicatorClassName="bg-accent"
              />
            </div>
          </div>

          <div
            role="tablist"
            aria-label="Verification perspectives"
            className="flex flex-wrap gap-1.5 rounded-lg border border-border bg-surface p-1 text-xs"
          >
            {(
              [
                ["comparison", `Comparison & Diff (${comparisonsQuery.data?.total ?? 0})`],
                ["tests", `Test Explorer (${testsQuery.data?.total ?? 0})`],
                ["diagnosis", `AI Diagnosis (${failuresQuery.data?.total ?? 0})`],
                ["report", "Report & Evidence"],
              ] as const
            ).map(([tabKey, label]) => (
              <button
                key={tabKey}
                type="button"
                role="tab"
                aria-selected={activeTab === tabKey}
                onClick={() => setActiveTab(tabKey)}
                className={`rounded-md px-3 py-1.5 font-medium transition ${
                  activeTab === tabKey
                    ? "bg-accent text-accent-ink"
                    : "text-ink-secondary hover:bg-surface-elevated hover:text-ink-primary"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {activeTab === "comparison" && (
            <ExecutionComparisonPanel
              comparisons={comparisonsQuery.data?.items ?? []}
              selectedTestCode={selectedTestCode}
              onSelectTestCode={(c) => setSelectedTestCode(c)}
            />
          )}

          {activeTab === "tests" && (
            <TestExplorerPanel
              tests={testsQuery.data?.items ?? []}
              outcomeFilter={outcomeFilter}
              categoryFilter={categoryFilter}
              invalidOnly={invalidOnly}
              onOutcomeChange={setOutcomeFilter}
              onCategoryChange={setCategoryFilter}
              onInvalidOnlyChange={setInvalidOnly}
              onInspectTest={(code) => {
                setSelectedTestCode(code);
                setActiveTab("comparison");
              }}
            />
          )}

          {activeTab === "diagnosis" && (
            <DiagnosisPanel failures={failuresQuery.data?.items ?? []} />
          )}

          {activeTab === "report" && <VerificationReportPanel report={detail.report} />}
        </>
      )}
    </div>
  );
}
