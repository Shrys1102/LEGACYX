import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitBranch, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import {
  extractBusinessRules,
  getRuleDependencyGraph,
  getRuleSourceTrace,
  listBusinessRules,
  listRuleExtractionRuns,
  validateBusinessRule,
} from "../../services/rulesService";
import { RuleDependencyGraphPanel } from "./components/RuleDependencyGraphPanel";
import { RuleDetailPanel } from "./components/RuleDetailPanel";
import { RuleExplorer } from "./components/RuleExplorer";

export function RulesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { data: sysInfo } = useSystemInfoQuery();

  const [projectId, setProjectId] = useState(searchParams.get("projectId") ?? "");
  const [selectedRuleId, setSelectedRuleId] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [enableAi, setEnableAi] = useState(true);
  const [viewMode, setViewMode] = useState<"explorer" | "graph">("explorer");

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
    retry: false,
  });

  useEffect(() => {
    if (!projectId && projectsQuery.data && projectsQuery.data.length > 0) {
      const id = projectsQuery.data[0].id;
      setProjectId(id);
      setSearchParams({ projectId: id }, { replace: true });
    }
  }, [projectId, projectsQuery.data, setSearchParams]);

  const rulesQuery = useQuery({
    queryKey: ["projects", projectId, "rules", categoryFilter, statusFilter],
    queryFn: () =>
      listBusinessRules(projectId, {
        category: categoryFilter || undefined,
        validation_status: statusFilter || undefined,
        limit: 100,
      }),
    enabled: Boolean(projectId),
    retry: false,
  });

  useEffect(() => {
    const items = rulesQuery.data?.items;
    if (items && items.length > 0 && !items.some((r) => r.rule_id === selectedRuleId)) {
      setSelectedRuleId(items[0].rule_id);
    }
  }, [rulesQuery.data, selectedRuleId]);

  const runsQuery = useQuery({
    queryKey: ["projects", projectId, "rules", "runs"],
    queryFn: () => listRuleExtractionRuns(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });

  const graphQuery = useQuery({
    queryKey: ["projects", projectId, "rules", "graph"],
    queryFn: () => getRuleDependencyGraph(projectId),
    enabled: Boolean(projectId && viewMode === "graph"),
    retry: false,
  });

  const sourceTraceQuery = useQuery({
    queryKey: ["projects", projectId, "rules", selectedRuleId, "source"],
    queryFn: () => getRuleSourceTrace(projectId, selectedRuleId!),
    enabled: Boolean(projectId && selectedRuleId),
    retry: false,
  });

  const extractMutation = useMutation({
    mutationFn: () => extractBusinessRules(projectId, enableAi),
    onSuccess: async (run) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "rules"] });
      notify({
        title: "Business rules extracted",
        message: `${run.total_rules_extracted} rule(s) via ${run.extraction_method}.`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({ title: "Rule extraction failed", message: (err as Error).message, tone: "error" });
    },
  });

  const validateMutation = useMutation({
    mutationFn: (vars: { status: "VALIDATED" | "REQUIRES_REVIEW" | "REJECTED"; comment: string }) =>
      validateBusinessRule(projectId, selectedRuleId!, {
        status: vars.status,
        comment: vars.comment || undefined,
      }),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: ["projects", projectId, "rules"] });
      notify({
        title: "Rule validation updated",
        message: `${updated.rule_code} -> ${updated.validation_status}`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({ title: "Review update failed", message: (err as Error).message, tone: "error" });
    },
  });

  const selectedRule = rulesQuery.data?.items.find((r) => r.rule_id === selectedRuleId) ?? null;
  const latestRun = runsQuery.data?.[0];
  const dbNotConfigured =
    (projectsQuery.error instanceof ApiRequestError && projectsQuery.error.status === 503) ||
    sysInfo?.database.status === "not_configured";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-ink-primary">
            Business Rules
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Hybrid deterministic IR rule extraction, dependency graphs, source traceability, and architect review workflow.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge
            label={sysInfo?.llm.configured ? `AI: ${sysInfo.llm.provider.toUpperCase()}` : "DETERMINISTIC MODE"}
            variant={sysInfo?.llm.configured ? "info" : "neutral"}
          />
        </div>
      </div>

      {dbNotConfigured && (
        <ErrorBanner
          title="PostgreSQL Persistence Not Configured"
          message="Set DATABASE_URL in .env and run 'alembic upgrade head' to persist and review extracted business rules."
          onRetry={() => void projectsQuery.refetch()}
        />
      )}

      <Panel
        title="Rule Extraction Control"
        description="Select an analyzed COBOL project and extract verifiable business rules"
        actions={
          <div className="flex items-center gap-1 rounded-md border border-border bg-canvas/60 p-0.5">
            <button
              type="button"
              aria-pressed={viewMode === "explorer"}
              onClick={() => setViewMode("explorer")}
              className={`rounded px-2.5 py-1 text-xs font-medium transition ${
                viewMode === "explorer"
                  ? "bg-surface-elevated text-ink-primary ring-1 ring-inset ring-border-strong"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              Rule Explorer
            </button>
            <button
              type="button"
              aria-pressed={viewMode === "graph"}
              onClick={() => setViewMode("graph")}
              className={`inline-flex items-center gap-1 rounded px-2.5 py-1 text-xs font-medium transition ${
                viewMode === "graph"
                  ? "bg-surface-elevated text-ink-primary ring-1 ring-inset ring-border-strong"
                  : "text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <GitBranch className="h-3.5 w-3.5 text-accent" /> Dependency Graph
            </button>
          </div>
        }
      >
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            {projectsQuery.data && projectsQuery.data.length > 0 && (
              <select
                aria-label="Select Project"
                value={projectId}
                onChange={(e) => {
                  setProjectId(e.target.value);
                  setSelectedRuleId(null);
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

            <label className="flex items-center gap-2 text-ink-secondary">
              <input
                type="checkbox"
                checked={enableAi}
                onChange={(e) => setEnableAi(e.target.checked)}
                className="rounded border-border bg-canvas"
              />
              <span>Enable AI Semantic Interpretation (when LLM configured)</span>
            </label>
          </div>

          <button
            type="button"
            disabled={!projectId || extractMutation.isPending || dbNotConfigured}
            onClick={() => extractMutation.mutate()}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
          >
            <Play className="h-3.5 w-3.5" />
            {extractMutation.isPending ? "Extracting Rules..." : "Extract Business Rules"}
          </button>
        </div>

        {latestRun && (
          <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-border pt-3 font-mono text-[11px] text-ink-secondary">
            <span>Latest Run: {latestRun.extraction_method}</span>
            <span>Total: {latestRun.total_rules_extracted}</span>
            <span>Validated: {latestRun.validated_count}</span>
            <span>Review/Ambiguous: {latestRun.ambiguous_count}</span>
            <span>Unsupported: {latestRun.unsupported_count}</span>
          </div>
        )}
      </Panel>

      {viewMode === "graph" ? (
        graphQuery.isLoading ? (
          <LoadingState label="Building business rule dependency graph..." />
        ) : graphQuery.data ? (
          <RuleDependencyGraphPanel graph={graphQuery.data} />
        ) : null
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Panel
            title={`Extracted Rules (${rulesQuery.data?.total ?? 0})`}
            description="Filter by category or validation state"
            className="lg:col-span-5"
          >
            <div className="mb-3 grid grid-cols-2 gap-2 text-xs">
              <select
                aria-label="Filter Category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="rounded-md border border-border bg-canvas px-2 py-1.5 text-ink-secondary"
              >
                <option value="">All Categories</option>
                <option value="FINANCIAL">FINANCIAL</option>
                <option value="ARITHMETIC">ARITHMETIC</option>
                <option value="VALIDATION">VALIDATION</option>
                <option value="CONDITIONAL">CONDITIONAL</option>
                <option value="ELIGIBILITY">ELIGIBILITY</option>
                <option value="ERROR_HANDLING">ERROR_HANDLING</option>
                <option value="DATA_TRANSFORMATION">DATA_TRANSFORMATION</option>
                <option value="FILE_PROCESSING">FILE_PROCESSING</option>
                <option value="CONTROL_FLOW">CONTROL_FLOW</option>
                <option value="INTER_PROGRAM_INTERACTION">INTER_PROGRAM_INTERACTION</option>
              </select>

              <select
                aria-label="Filter Status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-md border border-border bg-canvas px-2 py-1.5 text-ink-secondary"
              >
                <option value="">All Statuses</option>
                <option value="EXTRACTED">EXTRACTED</option>
                <option value="VALIDATED">VALIDATED</option>
                <option value="REQUIRES_REVIEW">REQUIRES_REVIEW</option>
                <option value="AMBIGUOUS">AMBIGUOUS</option>
                <option value="UNSUPPORTED">UNSUPPORTED</option>
                <option value="REJECTED">REJECTED</option>
              </select>
            </div>

            {rulesQuery.isLoading ? (
              <LoadingState label="Loading business rules..." />
            ) : rulesQuery.data ? (
              <RuleExplorer
                rules={rulesQuery.data.items}
                selectedRuleId={selectedRuleId}
                onSelectRule={(r) => setSelectedRuleId(r.rule_id)}
              />
            ) : (
              <EmptyState
                icon={GitBranch}
                title="No Rules Extracted"
                description="Run COBOL static analysis first, then extract business rules."
              />
            )}
          </Panel>

          <div className="lg:col-span-7">
            <RuleDetailPanel
              rule={selectedRule}
              sourceTrace={sourceTraceQuery.data}
              isReviewPending={validateMutation.isPending}
              onValidate={(statusVal, comment) => validateMutation.mutate({ status: statusVal, comment })}
            />
          </div>
        </div>
      )}
    </div>
  );
}
