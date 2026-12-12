import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Layers, Play, Search, ShieldAlert, XCircle } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { MonacoWorkbenchEditor } from "../../components/code/MonacoWorkbenchEditor";
import { EmptyState } from "../../components/shared/EmptyState";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useWorkspace } from "../../hooks/useWorkspace";
import { listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import {
  listProjectDependencyModernizations,
  modernizeProjectDependencies,
  reviewDependencyItem,
} from "../../services/dependencyService";
import type { DependencyInventoryItem } from "../../types/dependency";
import { DependencyFlowGraph } from "./components/DependencyFlowGraph";

type DependencyCategory = DependencyInventoryItem["category"];

function feasibilityVariant(f: string): "success" | "warning" | "danger" | "neutral" {
  if (f === "AUTOMATICALLY_MIGRATED") return "success";
  if (f === "PARTIALLY_MIGRATED" || f === "REQUIRES_HUMAN_REVIEW") return "warning";
  if (f === "UNSUPPORTED") return "danger";
  return "neutral";
}

function reviewVariant(s: string): "success" | "warning" | "danger" | "neutral" {
  if (s === "ACCEPTED" || s === "NOT_REQUIRED") return "success";
  if (s === "PENDING") return "warning";
  if (s === "BLOCKED") return "danger";
  return "neutral";
}

const CATEGORIES: Array<"ALL" | DependencyCategory> = [
  "ALL",
  "COPYBOOK",
  "SEQUENTIAL_FILE",
  "DB2_SQL",
  "VSAM",
  "CICS",
  "CALL",
  "JCL",
];

export function DependenciesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { activeProjectId, setActiveProjectId } = useWorkspace();
  const projectId = searchParams.get("projectId") ?? searchParams.get("project") ?? activeProjectId ?? "";
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [selectedArtifactPath, setSelectedArtifactPath] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<"ALL" | DependencyCategory>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [reviewComment, setReviewComment] = useState("");
  const queryClient = useQueryClient();
  const { notify } = useNotifications();

  const projectsQuery = useQuery({ queryKey: ["projects"], queryFn: listProjects });
  const effectiveProjectId = projectId || projectsQuery.data?.[0]?.id || "";

  useEffect(() => {
    if (!projectId && projectsQuery.data?.[0]?.id) {
      setSearchParams({ projectId: projectsQuery.data[0].id }, { replace: true });
    }
  }, [projectId, projectsQuery.data, setSearchParams]);

  useEffect(() => {
    if (effectiveProjectId && effectiveProjectId !== activeProjectId) {
      setActiveProjectId(effectiveProjectId);
    }
  }, [effectiveProjectId, activeProjectId, setActiveProjectId]);

  const plansQuery = useQuery({
    queryKey: ["dependency-modernizations", effectiveProjectId],
    queryFn: () => listProjectDependencyModernizations(effectiveProjectId),
    enabled: Boolean(effectiveProjectId),
  });

  const latest = plansQuery.data?.[0];

  useEffect(() => {
    if (latest?.inventories.length && !selectedItemId) {
      setSelectedItemId(latest.inventories[0].id);
    }
  }, [latest, selectedItemId]);

  useEffect(() => {
    if (latest?.generated_artifacts.length && !selectedArtifactPath) {
      setSelectedArtifactPath(latest.generated_artifacts[0].relative_path);
    }
  }, [latest, selectedArtifactPath]);

  const modernizeMut = useMutation({
    mutationFn: () => modernizeProjectDependencies(effectiveProjectId),
    onSuccess: (plan) => {
      queryClient.invalidateQueries({ queryKey: ["dependency-modernizations", effectiveProjectId] });
      notify({
        tone: "success",
        title: "Dependency modernization plan generated",
        message: `${plan.total_dependencies} dependencies mapped across ${plan.adapter_runs.length} adapters`,
      });
    },
    onError: (err) => {
      notify({
        tone: "error",
        title: "Dependency modernization failed",
        message: err instanceof ApiRequestError ? err.message : "Failed to run dependency engine",
      });
    },
  });

  const reviewMut = useMutation({
    mutationFn: (vars: {
      id: string;
      decision: "ACCEPTED" | "BLOCKED" | "NEEDS_CHANGES";
      comment?: string;
    }) => reviewDependencyItem(vars.id, vars.decision, "architect", vars.comment),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["dependency-modernizations", effectiveProjectId] });
      setReviewComment("");
      notify({
        tone: "info",
        title: `Dependency ${updated.dependency_code} updated`,
        message: `Human review status: ${updated.human_review_status}`,
      });
    },
  });

  const filteredInventories = useMemo(() => {
    const items = latest?.inventories ?? [];
    const q = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (categoryFilter !== "ALL" && item.category !== categoryFilter) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.dependency_code.toLowerCase().includes(q) ||
        item.related_program.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
      );
    });
  }, [latest, categoryFilter, searchQuery]);

  const activeItem: DependencyInventoryItem | undefined =
    latest?.inventories.find((i) => i.id === selectedItemId) ?? filteredInventories[0];

  const activeArtifact =
    latest?.generated_artifacts.find((a) => a.relative_path === selectedArtifactPath) ??
    latest?.generated_artifacts[0];

  const handleSelectProject = (nextId: string) => {
    setSelectedItemId(null);
    setSelectedArtifactPath(null);
    setActiveProjectId(nextId);
    setSearchParams({ projectId: nextId });
  };

  return (
    <div className="space-y-6 pb-6">
      <PageHeader
        kicker="Intelligence · Adapter Topology"
        title="Dependency Modernization Center"
        subtitle="Deterministic inventory and Java 21 adapter mapping for Copybooks, Sequential Files, DB2 SQL, VSAM, CICS, CALL, and JCL."
        actions={
          <>
            <select
              aria-label="Project Selector"
              value={effectiveProjectId}
              onChange={(e) => handleSelectProject(e.target.value)}
              className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs text-ink-primary focus:border-accent focus:outline-none"
            >
              {(projectsQuery.data ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            <Button
              variant="primary"
              disabled={!effectiveProjectId || modernizeMut.isPending}
              loading={modernizeMut.isPending}
              onClick={() => modernizeMut.mutate()}
            >
              <Play className="h-3.5 w-3.5" />
              {modernizeMut.isPending ? "Generating Plan..." : "Modernize Dependencies"}
            </Button>
          </>
        }
      />

      {!latest && !plansQuery.isLoading && (
        <EmptyState
          icon={Layers}
          title="No dependency modernization plan yet"
          description="Analyze project external dependencies and generate honest Java adapters for Copybooks, Sequential Files, DB2 SQL, VSAM, and CICS stubs."
          requirement="Click Modernize Dependencies above to scan active project sources."
        />
      )}

      {latest && (
        <>
          <div className="grid grid-cols-2 divide-y divide-border rounded-md border border-border bg-surface sm:grid-cols-5 sm:divide-x sm:divide-y-0">
            <div className="px-4 py-3">
              <div className="font-mono text-[10.5px] uppercase text-ink-muted">Total Dependencies</div>
              <div className="mt-1 font-mono text-xl font-semibold text-ink-primary tabular-nums">
                {latest.total_dependencies}
              </div>
            </div>
            <div className="px-4 py-3">
              <div className="font-mono text-[10.5px] uppercase text-ink-muted">Auto Migrated</div>
              <div className="mt-1 font-mono text-xl font-semibold text-verified tabular-nums">
                {(latest.report?.automatically_migrated ?? []).length}
              </div>
            </div>
            <div className="px-4 py-3">
              <div className="font-mono text-[10.5px] uppercase text-ink-muted">Partially Migrated</div>
              <div className="mt-1 font-mono text-xl font-semibold text-warning tabular-nums">
                {(latest.report?.partially_migrated ?? []).length}
              </div>
            </div>
            <div className="px-4 py-3">
              <div className="font-mono text-[10.5px] uppercase text-ink-muted">Human Review Req</div>
              <div className="mt-1 font-mono text-xl font-semibold text-warning tabular-nums">
                {(latest.report?.requires_human_review ?? []).length}
              </div>
            </div>
            <div className="px-4 py-3">
              <div className="font-mono text-[10.5px] uppercase text-ink-muted">Unsupported</div>
              <div className="mt-1 font-mono text-xl font-semibold text-danger tabular-nums">
                {(latest.report?.unsupported ?? []).length}
              </div>
            </div>
          </div>

          <Panel
            title="Interactive Architecture Topology"
            description="COBOL programs mapped through detected external dependencies to generated Java 21 adapters (click any node to inspect)"
            actions={
              <span className="font-mono text-[11px] text-ink-muted tabular-nums">
                v{latest.version_number} &middot; {latest.adapter_runs.length} adapter run(s)
              </span>
            }
          >
            <DependencyFlowGraph
              inventories={filteredInventories.length > 0 ? filteredInventories : latest.inventories}
              adapterRuns={latest.adapter_runs}
              selectedItemId={activeItem?.id ?? null}
              onSelectItem={(id) => setSelectedItemId(id)}
            />
          </Panel>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {CATEGORIES.map((cat) => {
                const count =
                  cat === "ALL"
                    ? latest.inventories.length
                    : latest.inventories.filter((i) => i.category === cat).length;
                if (cat !== "ALL" && count === 0) return null;
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setCategoryFilter(cat)}
                    className={`rounded-md border px-2.5 py-1 font-mono text-[11px] font-medium transition ${
                      categoryFilter === cat
                        ? "border-accent bg-accent-subtle text-accent"
                        : "border-border bg-surface text-ink-secondary hover:text-ink-primary"
                    }`}
                  >
                    {cat} ({count})
                  </button>
                );
              })}
            </div>

            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-ink-muted" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter dependencies or programs..."
                className="h-8 w-full rounded-md border border-border bg-surface pl-8 pr-2.5 text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <div className="xl:col-span-5">
              <Panel title={`Dependency Inventory (${filteredInventories.length})`}>
                <div className="max-h-[430px] space-y-2 overflow-y-auto pr-1 text-xs">
                  {filteredInventories.map((item) => {
                    const selected = activeItem?.id === item.id;
                    return (
                      <div
                        key={item.id}
                        role="button"
                        tabIndex={0}
                        onClick={() => setSelectedItemId(item.id)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelectedItemId(item.id);
                          }
                        }}
                        className={`rounded-md border p-3 transition ${
                          selected
                            ? "border-accent bg-accent-subtle"
                            : "border-border bg-surface-subtle hover:border-border-strong"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <span className="font-mono font-semibold text-ink-primary">
                              {item.dependency_code}
                            </span>{" "}
                            <span className="font-medium text-ink-primary">{item.name}</span>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusBadge label={item.category} variant="neutral" />
                            <StatusBadge
                              label={item.migration_feasibility}
                              variant={feasibilityVariant(item.migration_feasibility)}
                            />
                            <StatusBadge
                              label={`Review: ${item.human_review_status}`}
                              variant={reviewVariant(item.human_review_status)}
                            />
                          </div>
                        </div>

                        <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] text-ink-muted">
                          <span>Program: {item.related_program}</span>
                          <span>Risk: {item.risk_level}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </Panel>
            </div>

            <div className="space-y-4 xl:col-span-7">
              {activeItem && (() => {
                const activeAdapter = latest.adapter_runs.find(
                  (a) =>
                    a.dependency_id === activeItem.id ||
                    a.dependency_id === activeItem.dependency_code,
                );
                const reportEntries = [
                  ...(latest.report?.automatically_migrated ?? []),
                  ...(latest.report?.partially_migrated ?? []),
                  ...(latest.report?.requires_human_review ?? []),
                  ...(latest.report?.unsupported ?? []),
                  ...(latest.report?.not_applicable ?? []),
                ];
                const activeReportEntry = reportEntries.find(
                  (e) =>
                    e.dependency_id === activeItem.dependency_code ||
                    e.dependency_id === activeItem.id ||
                    e.dependency_name === activeItem.name,
                );
                const warningList = activeAdapter?.warnings ?? [];
                return (
                <Panel
                  title={`${activeItem.dependency_code} — ${activeItem.name}`}
                  description={`Group: ${activeItem.modernization_group} · Category: ${activeItem.category}`}
                  actions={
                    <StatusBadge
                      label={activeItem.migration_feasibility}
                      variant={feasibilityVariant(activeItem.migration_feasibility)}
                    />
                  }
                >
                  <div className="space-y-3 text-xs">
                    {(activeReportEntry?.current_behavior || activeItem.review_comment) && (
                      <div className="rounded border border-border bg-surface-subtle p-3 text-ink-secondary">
                        {activeReportEntry?.current_behavior ?? activeItem.review_comment}
                      </div>
                    )}

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <div className="rounded border border-border bg-surface-subtle p-2.5">
                        <div className="font-mono text-[10px] uppercase text-ink-muted">
                          Recommended Java Strategy
                        </div>
                        <div className="mt-1 font-mono text-[11px] text-ink-primary">
                          {activeReportEntry?.proposed_architecture ??
                            activeAdapter?.adapter_name ??
                            "Adapter interface generation"}
                        </div>
                      </div>
                      <div className="rounded border border-border bg-surface-subtle p-2.5">
                        <div className="font-mono text-[10px] uppercase text-ink-muted">
                          Target Runtime Technology
                        </div>
                        <div className="mt-1 font-mono text-[11px] text-ink-primary">
                          {activeReportEntry?.target_technology ?? "Spring Boot / Java 21"}
                        </div>
                      </div>
                    </div>

                    {warningList.length > 0 && (
                      <Alert variant="warning" className="px-3 py-2">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        <AlertDescription className="mt-0 text-[11px] text-warning">
                          {warningList.join(" · ")}
                        </AlertDescription>
                      </Alert>
                    )}

                    <div className="border-t border-border pt-3">
                      <div className="mb-2 text-[11px] font-medium text-ink-secondary">
                        Human Architect Review Decision
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          value={reviewComment}
                          onChange={(e) => setReviewComment(e.target.value)}
                          placeholder="Optional review note (e.g. Verified target datasource)..."
                          className="h-8 flex-1 rounded border border-border bg-surface-subtle px-2.5 text-xs text-ink-primary focus:border-accent focus:outline-none"
                        />
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={reviewMut.isPending}
                          onClick={() =>
                            reviewMut.mutate({
                              id: activeItem.id,
                              decision: "ACCEPTED",
                              comment: reviewComment || undefined,
                            })
                          }
                          className="border-emerald-500/40 bg-emerald-500/10 text-verified"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Accept
                        </Button>
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={reviewMut.isPending}
                          onClick={() =>
                            reviewMut.mutate({
                              id: activeItem.id,
                              decision: "BLOCKED",
                              comment: reviewComment || undefined,
                            })
                          }
                        >
                          <XCircle className="h-3.5 w-3.5" /> Block
                        </Button>
                      </div>
                    </div>
                  </div>
                </Panel>
                );
              })()}

              {latest.generated_artifacts.length > 0 && (
                <Panel
                  title={`Generated Java 21 Adapters & Stubs (${latest.generated_artifacts.length})`}
                  description={latest.report?.claim_note ?? "Read-only generated Java adapter source"}
                >
                  <div className="mb-3 flex flex-wrap gap-1.5">
                    {latest.generated_artifacts.map((art) => (
                      <button
                        key={art.relative_path}
                        type="button"
                        onClick={() => setSelectedArtifactPath(art.relative_path)}
                        className={`rounded border px-2 py-1 font-mono text-[11px] transition ${
                          activeArtifact?.relative_path === art.relative_path
                            ? "border-accent bg-accent-subtle text-accent"
                            : "border-border bg-surface-subtle text-ink-secondary hover:text-ink-primary"
                        }`}
                      >
                        {art.relative_path.split("/").pop()}
                      </button>
                    ))}
                  </div>
                  {activeArtifact && (
                    <div className="overflow-hidden rounded border border-border">
                      <MonacoWorkbenchEditor
                        value={activeArtifact.content}
                        language="java"
                        height="260px"
                        readOnly
                      />
                    </div>
                  )}
                </Panel>
              )}

              {(latest.report?.blockers?.length ?? 0) > 0 && (
                <Panel title="Explicit Dependency Migration Blockers">
                  <ul className="space-y-1.5 text-xs text-danger">
                    {latest.report.blockers.map((b, idx) => (
                      <li key={idx} className="flex items-start gap-2">
                        <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{b}</span>
                      </li>
                    ))}
                  </ul>
                </Panel>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
