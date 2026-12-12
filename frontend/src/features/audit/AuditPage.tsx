import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileCheck2,
  GitBranch,
  History,
  KeyRound,
  Lock,
  LogOut,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { DropdownMenu } from "../../components/ui/DropdownMenu";
import { Panel } from "../../components/ui/Panel";
import { Progress } from "../../components/ui/progress";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import {
  downloadEvidencePackage,
  fetchAuditEvents,
  fetchProjectTraceability,
  verifyAuditChain,
} from "../../services/auditService";
import { fetchAuthMe, loginWithPassword, logoutSession } from "../../services/authService";
import { listProjectMigrations } from "../../services/migrationService";
import type { AuditEventItem, TraceabilityChainItem } from "../../types/audit";

type AuditTab = "traceability" | "timeline" | "governance";

function lifecycleVariant(state: string): "success" | "warning" | "danger" | "info" | "neutral" {
  if (state === "APPROVED" || state === "VERIFIED" || state === "COMPILED") return "success";
  if (state === "REJECTED" || state === "FAILED" || state === "COMPILE_FAILED") return "danger";
  if (state === "NOT_VERIFIED" || state === "TOOLING_UNAVAILABLE") return "warning";
  if (state === "VALIDATED" || state === "GENERATED") return "info";
  return "neutral";
}

function chainVariant(status: string | undefined): "success" | "warning" | "danger" | "neutral" {
  if (status === "VERIFIED") return "success";
  if (status === "TAMPERED") return "danger";
  if (status === "EMPTY" || status === "LEGACY_UNHASHED_ROWS") return "warning";
  return "neutral";
}

function precisionVariant(precision: string): "success" | "warning" | "danger" {
  if (precision === "EXACT") return "success";
  if (precision === "APPROXIMATE") return "warning";
  return "danger";
}

function shortHash(value: string | null | undefined, length = 12): string {
  if (!value) return "—";
  return value.length <= length ? value : `${value.slice(0, length)}…`;
}

export function AuditPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();

  const [selectedProjectId, setSelectedProjectId] = useState<string>(
    searchParams.get("project_id") ?? "",
  );
  const [selectedMigrationId, setSelectedMigrationId] = useState<string>(
    searchParams.get("migration_id") ?? "",
  );
  const [activeTab, setActiveTab] = useState<AuditTab>("traceability");
  const [roleFilter, setRoleFilter] = useState<string>("");
  const [eventTypeFilter, setEventTypeFilter] = useState<string>("");
  const [selectedEvent, setSelectedEvent] = useState<AuditEventItem | null>(null);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [showAuthForm, setShowAuthForm] = useState(false);

  const authMeQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchAuthMe,
    retry: false,
  });

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
    retry: false,
  });

  const projects = projectsQuery.data ?? [];

  useEffect(() => {
    if (!selectedProjectId && projects.length > 0) {
      setSelectedProjectId(projects[0].id);
    }
  }, [projects, selectedProjectId]);

  const migrationsQuery = useQuery({
    queryKey: ["migrations", "project", selectedProjectId],
    queryFn: () => listProjectMigrations(selectedProjectId),
    enabled: Boolean(selectedProjectId),
    retry: false,
  });

  const migrations = migrationsQuery.data ?? [];

  const traceabilityQuery = useQuery({
    queryKey: ["audit", "traceability", selectedProjectId, selectedMigrationId],
    queryFn: () =>
      fetchProjectTraceability(selectedProjectId, selectedMigrationId || undefined),
    enabled: Boolean(selectedProjectId),
    retry: false,
  });

  const chainVerifyQuery = useQuery({
    queryKey: ["audit", "verify", selectedProjectId],
    queryFn: () => verifyAuditChain(selectedProjectId || undefined),
    enabled: !projectsQuery.isLoading && (projects.length === 0 || Boolean(selectedProjectId)),
    placeholderData: (prev) => prev,
    retry: false,
  });

  const timelineQuery = useQuery({
    queryKey: [
      "audit",
      "events",
      selectedProjectId,
      selectedMigrationId,
      roleFilter,
      eventTypeFilter,
    ],
    queryFn: () =>
      fetchAuditEvents({
        project_id: selectedProjectId || undefined,
        migration_id: selectedMigrationId || undefined,
        actor_role: roleFilter || undefined,
        event_type: eventTypeFilter || undefined,
        limit: 100,
      }),
    retry: false,
  });

  const loginMutation = useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) =>
      loginWithPassword(email, password),
    onSuccess: async (res) => {
      setLoginPassword("");
      setShowAuthForm(false);
      notify({
        title: "Signed in",
        message: `Authenticated as ${res.user.email} (${res.user.role}).`,
        tone: "success",
      });
      await queryClient.invalidateQueries();
    },
    onError: (err) => {
      const msg = err instanceof ApiRequestError ? err.message : "Authentication failed.";
      notify({ title: "Sign-in failed", message: msg, tone: "error" });
    },
  });

  const logoutMutation = useMutation({
    mutationFn: logoutSession,
    onSuccess: async () => {
      notify({
        title: "Signed out",
        message: "Access session cleared and refresh token revoked.",
        tone: "info",
      });
      await queryClient.invalidateQueries();
    },
  });

  const exportMutation = useMutation({
    mutationFn: (format: "zip" | "json" | "html") =>
      downloadEvidencePackage(selectedProjectId, format, selectedMigrationId || undefined),
    onSuccess: (filename, format) => {
      notify({
        title: `Evidence ${format.toUpperCase()} downloaded`,
        message: `Saved ${filename} with integrity metadata.`,
        tone: "success",
      });
    },
    onError: (err) => {
      const msg = err instanceof ApiRequestError ? err.message : "Export failed.";
      notify({ title: "Evidence export failed", message: msg, tone: "error" });
    },
  });

  const handleLoginSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!loginEmail.trim() || !loginPassword) return;
    loginMutation.mutate({ email: loginEmail.trim(), password: loginPassword });
  };

  const handleProjectChange = (pid: string) => {
    setSelectedProjectId(pid);
    setSelectedMigrationId("");
    const next = new URLSearchParams(searchParams);
    if (pid) next.set("project_id", pid);
    else next.delete("project_id");
    next.delete("migration_id");
    setSearchParams(next);
  };

  const handleMigrationChange = (mid: string) => {
    setSelectedMigrationId(mid);
    const next = new URLSearchParams(searchParams);
    if (mid) next.set("migration_id", mid);
    else next.delete("migration_id");
    setSearchParams(next);
  };

  const traceability = traceabilityQuery.data;
  const verifyResult = chainVerifyQuery.data;
  const auditEvents = timelineQuery.data?.items ?? [];
  const authMe = authMeQuery.data;
  const authBlocked =
    projectsQuery.error instanceof ApiRequestError && projectsQuery.error.status === 401;

  const repairRecords = (traceability?.links ?? []).flatMap((link) =>
    link.repair_history.map((rep) => {
      const approvals = Array.isArray(rep.approvals)
        ? (rep.approvals as Array<Record<string, unknown>>)
        : [];
      const latestApproval = approvals.length > 0 ? approvals[approvals.length - 1] : undefined;
      return {
        trace_id: link.trace_id,
        source_file: link.source_file,
        generated_file: link.generated_file,
        repair_id: String(rep.repair_id ?? ""),
        status: String(rep.status ?? "PROPOSED"),
        proposed_by_actor_id: rep.proposed_by_actor_id ? String(rep.proposed_by_actor_id) : null,
        approved_by: latestApproval?.reviewer
          ? String(latestApproval.reviewer)
          : rep.approved_by
            ? String(rep.approved_by)
            : null,
        decision_comment: latestApproval?.comment
          ? String(latestApproval.comment)
          : rep.decision_comment
            ? String(rep.decision_comment)
            : null,
        version_tag: String(link.migration_version?.version_tag ?? "unversioned"),
      };
    }),
  );

  const uniqueRepairs = Array.from(
    new Map(repairRecords.map((item) => [item.repair_id || item.trace_id, item])).values(),
  );

  const totalRulesCount = traceability?.completeness.total_business_rules ?? 0;
  const totalArtifactsCount = traceability?.completeness.total_generated_artifacts ?? 0;
  const totalTestsCount = (traceability?.links ?? []).reduce(
    (sum, item) => sum + item.test_cases.length,
    0,
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            M8 Governance · Immutable Hash Ledger &amp; Provenance
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
            Audit Reports
          </h1>
          <p className="mt-1 text-xs text-ink-secondary">
            End-to-end COBOL-to-Java traceability, cryptographic hash-chained audit ledger, RBAC
            session governance, and signed evidence export.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {authMe && (
            <StatusBadge
              label={
                authMe.authenticated
                  ? `${authMe.role}: ${authMe.email}`
                  : authMe.auth_enforced
                    ? "UNAUTHENTICATED"
                    : "ANON (TEST MODE)"
              }
              variant={
                authMe.authenticated
                  ? "success"
                  : authMe.auth_enforced
                    ? "danger"
                    : "warning"
              }
              dot
            />
          )}
          <button
            type="button"
            onClick={() => setShowAuthForm((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
          >
            <KeyRound className="h-3.5 w-3.5 text-accent" />
            <span>{authMe?.authenticated ? "Switch Account" : "Sign In"}</span>
          </button>
          {authMe?.authenticated && (
            <button
              type="button"
              onClick={() => logoutMutation.mutate()}
              disabled={logoutMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-secondary hover:border-border-strong hover:text-ink-primary"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign Out</span>
            </button>
          )}
        </div>
      </div>

      {(showAuthForm || authBlocked) && (
        <Panel
          title="Enterprise Identity & Role-Based Access"
          description="Authenticate with your LEGACYX account (ADMIN, ENGINEER, REVIEWER, or AUDITOR). Tokens are held only for this browser session."
        >
          <form onSubmit={handleLoginSubmit} className="grid gap-3 sm:grid-cols-3">
            <div>
              <label
                htmlFor="audit-login-email"
                className="mb-1 block text-xs font-medium text-ink-secondary"
              >
                Email
              </label>
              <input
                id="audit-login-email"
                type="email"
                required
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                placeholder="auditor@legacyx.local"
                className="w-full rounded-md border border-border bg-canvas px-3 py-1.5 text-xs text-ink-primary focus:border-accent focus:outline-none"
              />
            </div>
            <div>
              <label
                htmlFor="audit-login-password"
                className="mb-1 block text-xs font-medium text-ink-secondary"
              >
                Password
              </label>
              <input
                id="audit-login-password"
                type="password"
                required
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full rounded-md border border-border bg-canvas px-3 py-1.5 text-xs text-ink-primary focus:border-accent focus:outline-none"
              />
            </div>
            <div className="flex items-end">
              <button
                type="submit"
                disabled={loginMutation.isPending}
                className="inline-flex h-8 w-full items-center justify-center gap-1.5 rounded-md bg-accent px-4 text-xs font-semibold text-accent-ink transition hover:opacity-90 disabled:opacity-50"
              >
                <Lock className="h-3.5 w-3.5" />
                <span>{loginMutation.isPending ? "Signing in..." : "Authenticate"}</span>
              </button>
            </div>
          </form>
        </Panel>
      )}

      {projectsQuery.isError && !authBlocked && (
        <ErrorBanner
          title="Unable to load projects"
          message={
            projectsQuery.error instanceof Error
              ? projectsQuery.error.message
              : "Failed to query LEGACYX projects."
          }
          onRetry={() => projectsQuery.refetch()}
        />
      )}

      <Panel
        title="Scope & Evidence Export"
        description="Select a modernization project and optional migration snapshot to inspect traceability, integrity proofs, and export compliance bundles."
        actions={
          selectedProjectId ? (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => exportMutation.mutate("zip")}
                disabled={exportMutation.isPending}
                className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3 text-xs font-semibold text-accent-ink transition hover:opacity-90 disabled:opacity-50"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Export ZIP Bundle</span>
              </button>
              <button
                type="button"
                onClick={() => exportMutation.mutate("json")}
                disabled={exportMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
              >
                <span>JSON</span>
              </button>
              <button
                type="button"
                onClick={() => exportMutation.mutate("html")}
                disabled={exportMutation.isPending}
                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
              >
                <span>HTML</span>
              </button>
              <DropdownMenu
                triggerLabel="All Formats"
                options={[
                  {
                    id: "zip",
                    label: "ZIP Signed Bundle",
                    detail: "Manifest, JSON ledger & HTML report",
                    onSelect: () => exportMutation.mutate("zip"),
                    disabled: exportMutation.isPending,
                  },
                  {
                    id: "json",
                    label: "Structured JSON",
                    detail: "Machine-readable audit & traceability chain",
                    onSelect: () => exportMutation.mutate("json"),
                    disabled: exportMutation.isPending,
                  },
                  {
                    id: "html",
                    label: "Executive HTML Report",
                    detail: "Standalone compliance snapshot",
                    onSelect: () => exportMutation.mutate("html"),
                    disabled: exportMutation.isPending,
                  },
                ]}
              />
            </div>
          ) : undefined
        }
      >
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="audit-project-select"
              className="mb-1 block text-xs font-medium text-ink-secondary"
            >
              Project
            </label>
            <select
              id="audit-project-select"
              value={selectedProjectId}
              onChange={(e) => handleProjectChange(e.target.value)}
              className="w-full rounded-md border border-border bg-canvas px-3 py-1.5 text-xs text-ink-primary"
            >
              {projects.length === 0 ? (
                <option value="">No projects available</option>
              ) : (
                projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.id.slice(0, 8)})
                  </option>
                ))
              )}
            </select>
          </div>
          <div>
            <label
              htmlFor="audit-migration-select"
              className="mb-1 block text-xs font-medium text-ink-secondary"
            >
              Migration Version
            </label>
            <select
              id="audit-migration-select"
              value={selectedMigrationId}
              onChange={(e) => handleMigrationChange(e.target.value)}
              disabled={!selectedProjectId}
              className="w-full rounded-md border border-border bg-canvas px-3 py-1.5 text-xs text-ink-primary"
            >
              <option value="">Latest Migration Version</option>
              {migrations.map((m) => (
                <option key={m.migration_id} value={m.migration_id}>
                  {m.version_tag} — {m.lifecycle_state} / {m.compilation_status}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Panel>

      <Panel
        title="SHA-256 Audit Hash-Chain Integrity"
        description="Cryptographic verification of sequential append-only audit records."
        actions={
          <button
            type="button"
            onClick={() => chainVerifyQuery.refetch()}
            disabled={chainVerifyQuery.isFetching}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-elevated px-3 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-accent" />
            <span>{chainVerifyQuery.isFetching ? "Verifying..." : "Verify Integrity"}</span>
          </button>
        }
      >
        {chainVerifyQuery.isLoading ? (
          <LoadingState label="Checking SHA-256 audit hash chain..." />
        ) : chainVerifyQuery.isError ? (
          <ErrorBanner
            title="Audit chain verification failed"
            message={
              chainVerifyQuery.error instanceof Error
                ? chainVerifyQuery.error.message
                : "Unable to verify audit ledger."
            }
          />
        ) : verifyResult ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-3">
              <StatusBadge
                label={`CHAIN: ${verifyResult.status}`}
                variant={chainVariant(verifyResult.status)}
                dot
              />
              <span className="font-mono text-xs text-ink-secondary">
                Verified {verifyResult.verified_events} / {verifyResult.total_events} global events
              </span>
              <span className="font-mono text-xs text-ink-secondary">
                Project events: {verifyResult.project_events_count}
              </span>
              <span
                className="font-mono text-xs text-ink-muted"
                title={verifyResult.latest_event_hash ?? undefined}
              >
                Tip: {shortHash(verifyResult.latest_event_hash, 16)}
              </span>
            </div>

            {(verifyResult.tampered_event_ids.length > 0 ||
              verifyResult.broken_link_event_ids.length > 0 ||
              verifyResult.missing_sequence_numbers.length > 0) && (
              <div className="rounded-md border border-danger/35 bg-danger/10 p-3 text-xs text-danger">
                <div className="flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-4 w-4 text-danger" />
                  <span>Integrity Anomaly Detected</span>
                </div>
                <p className="mt-1 font-mono">
                  Tampered: {verifyResult.tampered_event_ids.length} | Broken links:{" "}
                  {verifyResult.broken_link_event_ids.length} | Missing sequences:{" "}
                  {verifyResult.missing_sequence_numbers.join(", ") || "none"}
                </p>
              </div>
            )}

            <p className="text-xs text-ink-muted">{verifyResult.trust_boundary_note}</p>
          </div>
        ) : null}
      </Panel>

      {selectedProjectId ? (
        traceabilityQuery.isLoading ? (
          <LoadingState label="Loading 15-link project traceability and lifecycle states..." />
        ) : traceabilityQuery.isError ? (
          <ErrorBanner
            title="Unable to build traceability report"
            message={
              traceabilityQuery.error instanceof Error
                ? traceabilityQuery.error.message
                : "Traceability request failed."
            }
            onRetry={() => traceabilityQuery.refetch()}
          />
        ) : traceability ? (
          <>
            <Panel
              title="Modernization Evidence Flow & Distinct Lifecycle States"
              description="Each verification and governance state stays explicitly separated; compilation or static validation never claims functional equivalence."
            >
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-medium text-ink-secondary">Lifecycle:</span>
                  {traceability.lifecycle_states.map((st) => (
                    <StatusBadge key={st} label={st} variant={lifecycleVariant(st)} dot />
                  ))}
                  {traceability.version_tag && (
                    <StatusBadge label={`VERSION: ${traceability.version_tag}`} variant="info" />
                  )}
                </div>

                <div className="grid gap-2 sm:grid-cols-4 lg:grid-cols-7">
                  {[
                    {
                      step: "1. COBOL Source",
                      detail: `${traceability.completeness.total_cobol_statements} stmts`,
                    },
                    { step: "2. Business Rules", detail: `${totalRulesCount} extracted` },
                    { step: "3. Java Output", detail: `${totalArtifactsCount} artifacts` },
                    { step: "4. Test Cases", detail: `${totalTestsCount} linked` },
                    {
                      step: "5. Verification",
                      detail: traceability.lifecycle_states.includes("VERIFIED")
                        ? "VERIFIED"
                        : traceability.lifecycle_states.includes("TOOLING_UNAVAILABLE")
                          ? "UNAVAILABLE"
                          : "PENDING / FAIL",
                    },
                    { step: "6. Repair History", detail: `${uniqueRepairs.length} proposals` },
                    {
                      step: "7. Approved Version",
                      detail: traceability.version_tag ?? "None",
                    },
                  ].map((node) => (
                    <div
                      key={node.step}
                      className="rounded-md border border-border bg-surface-elevated px-3 py-2"
                    >
                      <div className="text-[11px] font-medium text-ink-secondary">{node.step}</div>
                      <div className="mt-0.5 font-mono text-xs font-semibold text-ink-primary">
                        {node.detail}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </Panel>

            <div
              aria-label="Audit views"
              className="flex flex-wrap gap-1.5 rounded-lg border border-border bg-surface p-1"
            >
              <button
                type="button"
                aria-pressed={activeTab === "traceability"}
                onClick={() => setActiveTab("traceability")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                  activeTab === "traceability"
                    ? "bg-accent text-accent-ink"
                    : "text-ink-secondary hover:bg-surface-elevated hover:text-ink-primary"
                }`}
              >
                <GitBranch className="h-3.5 w-3.5" />
                <span>15-Link Traceability ({traceability.links.length})</span>
              </button>
              <button
                type="button"
                aria-pressed={activeTab === "timeline"}
                onClick={() => setActiveTab("timeline")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                  activeTab === "timeline"
                    ? "bg-accent text-accent-ink"
                    : "text-ink-secondary hover:bg-surface-elevated hover:text-ink-primary"
                }`}
              >
                <History className="h-3.5 w-3.5" />
                <span>Audit Timeline ({auditEvents.length})</span>
              </button>
              <button
                type="button"
                aria-pressed={activeTab === "governance"}
                onClick={() => setActiveTab("governance")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                  activeTab === "governance"
                    ? "bg-accent text-accent-ink"
                    : "text-ink-secondary hover:bg-surface-elevated hover:text-ink-primary"
                }`}
              >
                <FileCheck2 className="h-3.5 w-3.5" />
                <span>Repairs & Approvals ({uniqueRepairs.length})</span>
              </button>
            </div>

            {activeTab === "traceability" && (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-lg border border-border bg-surface p-3">
                    <div className="text-xs text-ink-secondary">COBOL Statement Coverage</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-ink-primary">
                      {traceability.completeness.cobol_coverage_pct.toFixed(1)}%
                    </div>
                    <Progress
                      value={traceability.completeness.cobol_coverage_pct}
                      aria-label="Audit COBOL statement coverage"
                      className="my-1.5 h-1.5"
                      indicatorClassName="bg-accent"
                    />
                    <div className="text-[11px] text-ink-muted">
                      {traceability.completeness.mapped_cobol_statements} /{" "}
                      {traceability.completeness.total_cobol_statements} statements mapped
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-3">
                    <div className="text-xs text-ink-secondary">Rule Coverage</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-ink-primary">
                      {traceability.completeness.rule_coverage_pct.toFixed(1)}%
                    </div>
                    <Progress
                      value={traceability.completeness.rule_coverage_pct}
                      aria-label="Audit business rule coverage"
                      className="my-1.5 h-1.5"
                      indicatorClassName="bg-info"
                    />
                    <div className="text-[11px] text-ink-muted">
                      {traceability.completeness.rules_with_java_mapping} Java /{" "}
                      {traceability.completeness.rules_with_test_coverage} tested of{" "}
                      {traceability.completeness.total_business_rules}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-3">
                    <div className="text-xs text-ink-secondary">Unmapped Java Artifacts</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-ink-primary">
                      {traceability.completeness.unmapped_java_artifacts.length}
                    </div>
                    <div className="text-[11px] text-ink-muted">
                      Total generated: {traceability.completeness.total_generated_artifacts}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-3">
                    <div className="text-xs text-ink-secondary">Unsupported / Unmapped COBOL</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-ink-primary">
                      {traceability.completeness.unsupported_constructs.length} /{" "}
                      {traceability.completeness.source_elements_without_target.length}
                    </div>
                    <div className="text-[11px] text-ink-muted">Explicitly preserved gaps</div>
                  </div>
                </div>

                <Panel
                  title="End-to-End Provenance Links"
                  description="COBOL Source -> IR & Business Rules -> Generated Java -> Test Cases -> Differential Verdict -> Repairs."
                >
                  {traceability.links.length === 0 ? (
                    <EmptyState
                      icon={GitBranch}
                      title="No traceability chains recorded yet"
                      description="Run COBOL analysis, business rule extraction, and Java migration to populate 15-link provenance."
                    />
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full border-collapse text-left text-xs">
                        <thead>
                          <tr className="border-b border-border text-ink-secondary">
                            <th className="py-2 pr-3 font-medium">COBOL Source</th>
                            <th className="py-2 pr-3 font-medium">Rules</th>
                            <th className="py-2 pr-3 font-medium">Generated Java Target</th>
                            <th className="py-2 pr-3 font-medium">Precision</th>
                            <th className="py-2 pr-3 font-medium">Verification</th>
                            <th className="py-2 font-medium">Repairs</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border/60">
                          {traceability.links.map((item: TraceabilityChainItem) => (
                            <tr key={item.trace_id} className="align-top">
                              <td className="py-2.5 pr-3">
                                <div className="font-mono font-medium text-ink-primary">
                                  {item.source_file}:{item.source_line_range}
                                </div>
                                <div className="font-mono text-[11px] text-ink-muted">
                                  {item.program_id} | {item.ast_ir_node_id} | sha{" "}
                                  {shortHash(item.source_sha256, 8)}
                                </div>
                              </td>
                              <td className="py-2.5 pr-3 font-mono text-ink-secondary">
                                {item.business_rules.length > 0
                                  ? item.business_rules
                                      .map((r) => String(r.rule_code ?? r.rule_id ?? "rule"))
                                      .join(", ")
                                  : "—"}
                              </td>
                              <td className="py-2.5 pr-3">
                                <div className="font-mono text-ink-primary">
                                  {item.target_class}.{item.target_method} ({item.java_line_range})
                                </div>
                                <div className="font-mono text-[11px] text-ink-muted">
                                  {item.generated_file} | sha {shortHash(item.target_sha256, 8)}
                                </div>
                              </td>
                              <td className="py-2.5 pr-3">
                                <StatusBadge
                                  label={item.mapping_precision}
                                  variant={precisionVariant(item.mapping_precision)}
                                />
                              </td>
                              <td className="py-2.5 pr-3 font-mono text-ink-secondary">
                                <div>
                                  {String(item.comparison_summary?.verdict ?? "NOT_VERIFIED")}
                                </div>
                                <div className="text-[11px] text-ink-muted">
                                  {item.test_cases.length} tests
                                </div>
                              </td>
                              <td className="py-2.5 font-mono text-ink-secondary">
                                {item.repair_history.length}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </Panel>

                {(traceability.completeness.unmapped_java_artifacts.length > 0 ||
                  traceability.completeness.unsupported_constructs.length > 0) && (
                  <Panel title="Explicit Gaps & Unsupported Constructs">
                    <div className="grid gap-4 md:grid-cols-2 text-xs">
                      <div>
                        <div className="font-medium text-ink-secondary">
                          Unmapped Java Artifacts
                        </div>
                        <ul className="mt-1 list-disc pl-4 font-mono text-ink-muted">
                          {traceability.completeness.unmapped_java_artifacts.length === 0 ? (
                            <li>None</li>
                          ) : (
                            traceability.completeness.unmapped_java_artifacts.map((art) => (
                              <li key={art}>{art}</li>
                            ))
                          )}
                        </ul>
                      </div>
                      <div>
                        <div className="font-medium text-ink-secondary">
                          Unsupported COBOL Constructs
                        </div>
                        <ul className="mt-1 list-disc pl-4 font-mono text-ink-muted">
                          {traceability.completeness.unsupported_constructs.length === 0 ? (
                            <li>None detected</li>
                          ) : (
                            traceability.completeness.unsupported_constructs.map((uc, idx) => (
                              <li key={`${String(uc.construct ?? idx)}-${idx}`}>
                                {String(uc.construct ?? uc.category ?? "Unsupported")} —{" "}
                                {String(uc.reason ?? "")}
                              </li>
                            ))
                          )}
                        </ul>
                      </div>
                    </div>
                  </Panel>
                )}
              </div>
            )}

            {activeTab === "timeline" && (
              <Panel
                title="Immutable Audit Event Ledger"
                description="Newest events first, linked backwards by SHA-256 hashes."
                actions={
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label="Filter by actor role"
                      value={roleFilter}
                      onChange={(e) => setRoleFilter(e.target.value)}
                      className="rounded-md border border-border bg-canvas px-2 py-1 text-xs text-ink-primary"
                    >
                      <option value="">All Roles</option>
                      <option value="ADMIN">ADMIN</option>
                      <option value="ENGINEER">ENGINEER</option>
                      <option value="REVIEWER">REVIEWER</option>
                      <option value="AUDITOR">AUDITOR</option>
                    </select>
                    <input
                      aria-label="Filter by event type"
                      type="text"
                      value={eventTypeFilter}
                      onChange={(e) => setEventTypeFilter(e.target.value)}
                      placeholder="Filter event_type..."
                      className="rounded-md border border-border bg-canvas px-2 py-1 text-xs text-ink-primary"
                    />
                  </div>
                }
              >
                {auditEvents.length === 0 ? (
                  <EmptyState
                    icon={History}
                    title="No matching audit events"
                    description="Adjust role or event type filters or run modernization actions to record ledger entries."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-left text-xs">
                      <thead>
                        <tr className="border-b border-border text-ink-secondary">
                          <th className="py-2 pr-3 font-medium">Seq</th>
                          <th className="py-2 pr-3 font-medium">Event</th>
                          <th className="py-2 pr-3 font-medium">Actor / Role</th>
                          <th className="py-2 pr-3 font-medium">Outcome</th>
                          <th className="py-2 pr-3 font-medium">Version</th>
                          <th className="py-2 font-medium">Hash Chain</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/60 font-mono">
                        {auditEvents.map((ev) => {
                          const isSelected = selectedEvent?.event_id === ev.event_id;
                          return (
                            <tr
                              key={ev.event_id}
                              onClick={() => setSelectedEvent(isSelected ? null : ev)}
                              className={`cursor-pointer align-top transition ${
                                isSelected ? "bg-accent-subtle" : "hover:bg-surface-elevated/40"
                              }`}
                            >
                              <td className="py-2 pr-3 text-ink-secondary">#{ev.sequence_number}</td>
                              <td className="py-2 pr-3">
                                <div className="text-ink-primary">{ev.event_type}</div>
                                <div className="text-[11px] text-ink-muted">
                                  {ev.entity_type}:{ev.entity_id.slice(0, 12)}
                                </div>
                              </td>
                              <td className="py-2 pr-3 text-ink-secondary">
                                <div>{ev.actor_role ?? "SYSTEM"}</div>
                                <div className="text-[11px] text-ink-muted">
                                  corr {shortHash(ev.correlation_id, 10)}
                                </div>
                              </td>
                              <td className="py-2 pr-3">
                                <StatusBadge
                                  label={ev.outcome}
                                  variant={
                                    ev.outcome === "DENIED" || ev.outcome === "FAILED"
                                      ? "danger"
                                      : "success"
                                  }
                                />
                              </td>
                              <td className="py-2 pr-3 text-ink-muted">{ev.version_tag ?? "—"}</td>
                              <td className="py-2 text-[11px] text-ink-muted">
                                <div title={ev.previous_event_hash}>
                                  prev: {shortHash(ev.previous_event_hash, 10)}
                                </div>
                                <div title={ev.event_hash} className="text-ink-secondary">
                                  hash: {shortHash(ev.event_hash, 10)}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                    {selectedEvent && (
                      <div className="mt-4 rounded-md border border-border bg-canvas p-3 text-xs space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold text-ink-primary">
                            Event #{selectedEvent.sequence_number}: {selectedEvent.event_type}
                          </span>
                          <button
                            type="button"
                            onClick={() => setSelectedEvent(null)}
                            className="text-ink-muted hover:text-ink-primary"
                          >
                            Close
                          </button>
                        </div>
                        <div className="grid gap-1 font-mono text-[11px] text-ink-secondary">
                          <div>Event ID: {selectedEvent.event_id}</div>
                          <div>Timestamp: {selectedEvent.created_at}</div>
                          <div>Actor ID: {selectedEvent.actor_id ?? "system"} ({selectedEvent.actor_role ?? "SYSTEM"})</div>
                          <div>Correlation ID: {selectedEvent.correlation_id ?? "—"}</div>
                          <div>Prev Hash: {selectedEvent.previous_event_hash}</div>
                          <div>Event Hash: {selectedEvent.event_hash}</div>
                        </div>
                        <pre className="max-h-48 overflow-auto rounded border border-border bg-surface p-2 font-mono text-[11px] text-ink-primary">
                          {JSON.stringify({ artifact_hashes: selectedEvent.artifact_hashes, payload: selectedEvent.payload }, null, 2)}
                        </pre>
                      </div>
                    )}
                  </div>
                )}
              </Panel>
            )}

            {activeTab === "governance" && (
              <Panel
                title="Repair Proposals, Human Approvals & Separation of Duties"
                description="Self-approval by the proposing engineer is enforced against separation-of-duties policy on the server."
              >
                {uniqueRepairs.length === 0 ? (
                  <EmptyState
                    icon={FileCheck2}
                    title="No repair proposals recorded for this scope"
                    description="When M5 detects a behavioral divergence and M6 proposes a patch, its proposal, reviewer decision, and version tag appear here."
                  />
                ) : (
                  <div className="space-y-3">
                    {uniqueRepairs.map((rep) => (
                      <div
                        key={rep.repair_id || rep.trace_id}
                        className="rounded-md border border-border bg-surface-elevated p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2 font-mono">
                            {rep.status === "APPLIED" || rep.status === "APPROVED" ? (
                              <CheckCircle2 className="h-4 w-4 text-verified" />
                            ) : rep.status === "REJECTED" ? (
                              <XCircle className="h-4 w-4 text-danger" />
                            ) : (
                              <AlertTriangle className="h-4 w-4 text-warning" />
                            )}
                            <span className="font-semibold text-ink-primary">
                              Repair {rep.repair_id.slice(0, 8) || "linked"}
                            </span>
                            <span className="text-ink-muted">({rep.generated_file})</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <StatusBadge
                              label={rep.status}
                              variant={lifecycleVariant(rep.status)}
                            />
                            <StatusBadge label={rep.version_tag} variant="info" />
                          </div>
                        </div>
                        <div className="mt-2 grid gap-2 font-mono text-[11px] text-ink-secondary sm:grid-cols-3">
                          <div>Proposer Actor: {rep.proposed_by_actor_id ?? "system"}</div>
                          <div>Reviewer: {rep.approved_by ?? "Pending human review"}</div>
                          <div>Note: {rep.decision_comment ?? "—"}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Panel>
            )}
          </>
        ) : null
      ) : (
        <EmptyState
          icon={ShieldCheck}
          title="Select a project to inspect enterprise audit evidence"
          description="Create or upload a COBOL project first, then verify ledger integrity, inspect 15-link provenance, and export compliance bundles."
        />
      )}
    </div>
  );
}
