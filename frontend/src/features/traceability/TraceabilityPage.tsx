import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, GitBranch } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { SearchField, Select } from "../../components/ui/FormControls";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "../../components/ui/accordion";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { LifecycleStateStrip } from "../../components/ui/LifecycleStateStrip";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Progress } from "../../components/ui/progress";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useWorkspace } from "../../hooks/useWorkspace";
import { listProjects } from "../../services/analysisService";
import { fetchProjectTraceability } from "../../services/auditService";
import { listProjectMigrations } from "../../services/migrationService";
import type { TraceabilityChainItem } from "../../types/audit";
import { ProvenanceFlowGraph } from "./components/ProvenanceFlowGraph";

function precisionVariant(precision: string): "success" | "warning" | "danger" {
  if (precision === "EXACT") return "success";
  if (precision === "APPROXIMATE") return "warning";
  return "danger";
}

function shortHash(val: string | null | undefined): string {
  if (!val) return "—";
  return `${val.slice(0, 10)}…`;
}

export function TraceabilityPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { activeProjectId, setActiveProjectId } = useWorkspace();

  const [projectId, setProjectId] = useState(
    searchParams.get("projectId") ?? activeProjectId ?? "",
  );
  const [migrationId, setMigrationId] = useState(searchParams.get("migrationId") ?? "");
  const [precisionFilter, setPrecisionFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedTraceId, setSelectedTraceId] = useState<string>("");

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

  const migrationsQuery = useQuery({
    queryKey: ["projects", projectId, "migrations"],
    queryFn: () => listProjectMigrations(projectId),
    enabled: Boolean(projectId),
    retry: false,
  });
  const migrations = Array.isArray(migrationsQuery.data) ? migrationsQuery.data : [];

  const traceQuery = useQuery({
    queryKey: ["traceability", projectId, migrationId],
    queryFn: () => fetchProjectTraceability(projectId, migrationId || undefined),
    enabled: Boolean(projectId),
    retry: false,
  });

  const report = traceQuery.data;

  const filteredLinks = useMemo(() => {
    const items = report?.links ?? [];
    const q = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (precisionFilter !== "ALL" && item.mapping_precision !== precisionFilter) return false;
      if (
        q &&
        !item.source_file.toLowerCase().includes(q) &&
        !item.target_class.toLowerCase().includes(q) &&
        !item.ast_ir_node_id.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [report?.links, precisionFilter, searchQuery]);

  const activeLink: TraceabilityChainItem | null =
    filteredLinks.find((l) => l.trace_id === selectedTraceId) ?? filteredLinks[0] ?? null;

  const totalRules = report?.completeness.total_business_rules ?? 0;
  const testedRulePct =
    totalRules > 0
      ? (((report?.completeness.rules_with_test_coverage ?? 0) / totalRules) * 100).toFixed(1)
      : "0.0";

  return (
    <div className="space-y-6 pb-6">
      <PageHeader
        kicker="Governance · Provenance Explorer"
        title="Traceability Center"
        subtitle="15-link provenance matrix connecting COBOL source spans and hashes through IR, rules, Java artifacts, tests, diagnoses, repairs, and regressions."
        actions={
          <>
            <select
              aria-label="Traceability project"
              value={projectId}
              onChange={(e) => {
                setProjectId(e.target.value);
                setActiveProjectId(e.target.value);
                setMigrationId("");
                setSearchParams({ projectId: e.target.value }, { replace: true });
              }}
              className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs text-ink-primary"
            >
              <option value="">Select project...</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            <select
              aria-label="Traceability migration version"
              value={migrationId}
              onChange={(e) => setMigrationId(e.target.value)}
              disabled={!projectId}
              className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs text-ink-primary disabled:opacity-50"
            >
              <option value="">Latest Migration</option>
              {migrations.map((m) => (
                <option key={m.migration_id} value={m.migration_id}>
                  {m.version_tag} ({m.lifecycle_state})
                </option>
              ))}
            </select>
          </>
        }
      />

      {traceQuery.isError && (
        <ErrorBanner
          title="Unable to load 15-link traceability"
          message={
            traceQuery.error instanceof Error
              ? traceQuery.error.message
              : "Traceability API returned an error."
          }
          onRetry={() => void traceQuery.refetch()}
        />
      )}

      {!projectId ? (
        <EmptyState
          icon={GitBranch}
          title="Select a Project"
          description="Choose a project to inspect full source-to-verification traceability and coverage gaps."
        />
      ) : traceQuery.isLoading ? (
        <LoadingState label="Correlating 15-link modernization provenance..." />
      ) : report ? (
        <>
          <Panel
            title={`Lifecycle & Provenance Completeness — ${report.project_name}`}
            description="No synthetic mappings: missing source, target, or test links remain explicitly visible"
            actions={
              report.version_tag && (
                <StatusBadge label={`VERSION: ${report.version_tag}`} variant="accent" />
              )
            }
          >
            <div className="space-y-4">
              <LifecycleStateStrip activeStates={report.lifecycle_states} />

              <div className="grid grid-cols-2 divide-y divide-border rounded-md border border-border bg-surface-subtle text-xs lg:grid-cols-5 lg:divide-x lg:divide-y-0">
                <div className="p-3">
                  <div className="font-mono text-[10px] uppercase text-ink-muted">
                    COBOL Statement Map
                  </div>
                  <div className="mt-1 font-mono text-xl font-semibold text-ink-primary tabular-nums">
                    {report.completeness.cobol_coverage_pct.toFixed(1)}%
                  </div>
                  <Progress
                    value={report.completeness.cobol_coverage_pct}
                    aria-label="COBOL statement coverage"
                    className="my-1.5 h-1.5"
                    indicatorClassName="bg-accent"
                  />
                  <div className="text-[11px] text-ink-muted tabular-nums">
                    {report.completeness.mapped_cobol_statements} /{" "}
                    {report.completeness.total_cobol_statements} mapped
                  </div>
                </div>
                <div className="p-3">
                  <div className="font-mono text-[10px] uppercase text-ink-muted">
                    Code-Mapped Rules
                  </div>
                  <div className="mt-1 font-mono text-xl font-semibold text-ink-primary tabular-nums">
                    {report.completeness.rule_coverage_pct.toFixed(1)}%
                  </div>
                  <Progress
                    value={report.completeness.rule_coverage_pct}
                    aria-label="Rule code-mapping coverage"
                    className="my-1.5 h-1.5"
                    indicatorClassName="bg-info"
                  />
                  <div className="text-[11px] text-ink-muted tabular-nums">
                    {report.completeness.rules_with_java_mapping} direct / {totalRules} rules
                  </div>
                </div>
                <div className="p-3">
                  <div className="font-mono text-[10px] uppercase text-ink-muted">
                    Test-Exercised Rules
                  </div>
                  <div className="mt-1 font-mono text-xl font-semibold text-verified tabular-nums">
                    {testedRulePct}%
                  </div>
                  <Progress
                    value={Number(testedRulePct)}
                    aria-label="Test-exercised rule coverage"
                    className="my-1.5 h-1.5"
                    indicatorClassName="bg-verified"
                  />
                  <div className="text-[11px] text-ink-muted tabular-nums">
                    {report.completeness.rules_with_test_coverage} tested / {totalRules} total
                  </div>
                </div>
                <div className="p-3">
                  <div className="font-mono text-[10px] uppercase text-ink-muted">
                    Unmapped Java Files
                  </div>
                  <div className="mt-1 font-mono text-xl font-semibold text-ink-primary tabular-nums">
                    {report.completeness.unmapped_java_artifacts.length}
                  </div>
                  <div className="text-[11px] text-ink-muted tabular-nums">
                    of {report.completeness.total_generated_artifacts} generated files
                  </div>
                </div>
                <div className="p-3">
                  <div className="font-mono text-[10px] uppercase text-ink-muted">
                    Unsupported / Unmapped
                  </div>
                  <div className="mt-1 font-mono text-xl font-semibold text-warning tabular-nums">
                    {report.completeness.unsupported_constructs.length} /{" "}
                    {report.completeness.source_elements_without_target.length}
                  </div>
                  <div className="text-[11px] text-ink-muted">Explicit gaps preserved</div>
                </div>
              </div>
            </div>
          </Panel>

          {activeLink && (
            <Panel
              title={`Interactive Provenance Graph — ${activeLink.source_line_range} -> ${activeLink.target_class}`}
              description="Visual 15-stage end-to-end provenance chain for the selected source mapping"
              actions={
                <StatusBadge
                  label={activeLink.mapping_precision}
                  variant={precisionVariant(activeLink.mapping_precision)}
                />
              }
            >
              <ProvenanceFlowGraph link={activeLink} />
            </Panel>
          )}

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <Panel
                title={`Provenance Links (${filteredLinks.length})`}
                description="Click any row to inspect the complete 15-stage chain"
                actions={
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <SearchField
                      wrapperClassName="w-44"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Filter source/class/IR..."
                    />
                    <Select
                      aria-label="Filter by mapping precision"
                      value={precisionFilter}
                      onChange={(e) => setPrecisionFilter(e.target.value)}
                      className="w-36"
                    >
                      <option value="ALL">All Precision</option>
                      <option value="EXACT">EXACT</option>
                      <option value="APPROXIMATE">APPROXIMATE</option>
                      <option value="INCOMPLETE">INCOMPLETE</option>
                    </Select>
                  </div>
                }
              >
                {filteredLinks.length === 0 ? (
                  <EmptyState
                    icon={GitBranch}
                    title="No Traceability Records"
                    description="Run COBOL analysis, rule extraction, and Java migration to build verifiable source-to-target links."
                  />
                ) : (
                  <div className="max-h-[460px] divide-y divide-border overflow-y-auto rounded border border-border text-xs">
                    {filteredLinks.map((link) => {
                      const active = activeLink?.trace_id === link.trace_id;
                      return (
                        <button
                          key={link.trace_id}
                          type="button"
                          onClick={() => setSelectedTraceId(link.trace_id)}
                          className={`flex w-full items-start justify-between gap-3 px-3.5 py-2.5 text-left transition ${
                            active ? "bg-accent-subtle" : "hover:bg-surface-elevated/50"
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="font-mono font-medium text-ink-primary">
                              {link.source_line_range} &rarr; {link.target_class}.{link.target_method}
                            </div>
                            <div className="mt-0.5 font-mono text-[11px] text-ink-muted tabular-nums">
                              IR {link.ast_ir_node_id} &middot; {link.business_rules.length} rule(s) &middot;{" "}
                              {link.test_cases.length} test(s) &middot; {link.repair_history.length} repair(s)
                            </div>
                          </div>
                          <StatusBadge
                            label={link.mapping_precision}
                            variant={precisionVariant(link.mapping_precision)}
                          />
                        </button>
                      );
                    })}
                  </div>
                )}
              </Panel>
            </div>

            <div className="lg:col-span-5">
              <Panel
                title="15-Link Chain Relationship Inspector"
                description="Auditable evidence chain for selected record"
              >
                {!activeLink ? (
                  <div className="text-xs text-ink-muted">
                    Select a traceability row on the left to inspect all 15 provenance stages.
                  </div>
                ) : (
                  <div className="space-y-2.5 text-xs">
                    <Accordion
                      type="multiple"
                      defaultValue={[
                        "1-2. COBOL Source & SHA-256",
                        "3-5. AST/IR & Migration IR",
                        "6. Generated Java & SHA-256",
                        "8-11. Tests, Runs & Comparisons",
                      ]}
                      className="rounded-md border border-border bg-surface-subtle px-3"
                    >
                      {[
                        {
                          step: "1-2. COBOL Source & SHA-256",
                          val: `${activeLink.source_line_range} (sha256: ${shortHash(activeLink.source_sha256)})`,
                        },
                        {
                          step: "3-5. AST/IR & Migration IR",
                          val: `${activeLink.ast_ir_node_id} -> ${activeLink.migration_ir_element}`,
                        },
                        {
                          step: "4. Linked Business Rules",
                          val:
                            activeLink.business_rules.length > 0
                              ? activeLink.business_rules
                                  .map((r) => `${r.rule_code} (${r.validation_status})`)
                                  .join(", ")
                              : "No linked business rule",
                        },
                        {
                          step: "6. Generated Java & SHA-256",
                          val: `${activeLink.java_line_range} (sha256: ${shortHash(activeLink.target_sha256)}, ${activeLink.transformation_method})`,
                        },
                        {
                          step: "7. Dependency Adapters",
                          val:
                            activeLink.dependency_adapters.length > 0
                              ? activeLink.dependency_adapters
                                  .map((d) => `${d.dependency_code}:${d.review_status}`)
                                  .join(", ")
                              : "None triggered",
                        },
                        {
                          step: "8-11. Tests, Runs & Comparisons",
                          val: `tests=${activeLink.test_cases.length}, COBOL completed=${String(activeLink.cobol_execution_summary.completed ?? 0)}, Java completed=${String(activeLink.java_execution_summary.completed ?? 0)}, eq=${String(activeLink.comparison_summary.equivalent ?? 0)}, diff=${String(activeLink.comparison_summary.not_equivalent ?? 0)}`,
                        },
                        {
                          step: "12-15. RCA, Repairs & Regression",
                          val: `diagnoses=${activeLink.failure_diagnoses.length}, repairs=${activeLink.repair_history.length}, version=${String(activeLink.migration_version.version_tag ?? "—")} (${String(activeLink.migration_version.approval_status ?? "—")})`,
                        },
                      ].map((row) => (
                        <AccordionItem key={row.step} value={row.step}>
                          <AccordionTrigger className="py-2 font-mono text-[10px] uppercase tracking-wider text-ink-muted hover:text-ink-primary">
                            {row.step}
                          </AccordionTrigger>
                          <AccordionContent className="break-all font-mono text-[11px] text-ink-primary">
                            {row.val}
                          </AccordionContent>
                        </AccordionItem>
                      ))}
                    </Accordion>

                    {report.completeness.unsupported_constructs.length > 0 && (
                      <Alert variant="warning" className="px-3 py-2">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        <AlertDescription className="mt-0 text-[11px] text-warning">
                          {report.completeness.unsupported_constructs.length} unsupported COBOL construct(s) excluded cleanly from equivalence guarantees.
                        </AlertDescription>
                      </Alert>
                    )}

                    {report.completeness.source_elements_without_target.length === 0 &&
                      report.completeness.unsupported_constructs.length === 0 && (
                        <Alert variant="success" className="px-3 py-2">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          <AlertDescription className="mt-0 text-[11px] text-verified">
                            Every parsed COBOL IR statement maps explicitly to generated Java targets.
                          </AlertDescription>
                        </Alert>
                      )}
                  </div>
                )}
              </Panel>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
