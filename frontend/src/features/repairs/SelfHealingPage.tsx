import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Play, RotateCcw, Sparkles, Wrench, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { UnifiedDiffViewer } from "../../components/code/UnifiedDiffViewer";
import { EmptyState } from "../../components/shared/EmptyState";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { ConfirmDialog } from "../../components/ui/ConfirmDialog";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import { getCachedUser } from "../../services/authService";
import { listProjectMigrations } from "../../services/migrationService";
import {
  applyRepair,
  approveRepair,
  diagnoseVerificationFailures,
  listMigrationRepairs,
  listVerificationDiagnoses,
  proposeFixForDiagnosis,
  rejectRepair,
  rollbackRepair,
  validateRepair,
} from "../../services/repairService";
import { listMigrationVerifications } from "../../services/verificationService";
import { formatUtcTimestamp } from "../../utils/format";

function repairBadgeVariant(status: string) {
  if (status === "REGRESSION_PASSED") return "success" as const;
  if (status === "REJECTED" || status === "REGRESSION_FAILED" || status === "ROLLED_BACK") {
    return "danger" as const;
  }
  if (status === "APPROVED" || status === "PATCH_APPLIED") return "info" as const;
  return "warning" as const;
}

export function SelfHealingPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();

  const [projectId, setProjectId] = useState(searchParams.get("projectId") ?? "");
  const [migrationId, setMigrationId] = useState("");
  const [verificationId, setVerificationId] = useState("");
  const [selectedRepairId, setSelectedRepairId] = useState("");
  const [pendingRejectId, setPendingRejectId] = useState<string | null>(null);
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
    const runs = migrationsQuery.data ?? [];
    if (runs.length > 0 && !runs.some((m) => m.migration_id === migrationId)) {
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
    if (runs.length > 0 && !runs.some((v) => v.verification_id === verificationId)) {
      setVerificationId(runs[0].verification_id);
    } else if (runs.length === 0) {
      setVerificationId("");
    }
  }, [verificationsQuery.data, verificationId]);

  const diagnosesQuery = useQuery({
    queryKey: ["verifications", verificationId, "diagnoses"],
    queryFn: () => listVerificationDiagnoses(verificationId),
    enabled: Boolean(verificationId),
    retry: false,
  });

  const repairsQuery = useQuery({
    queryKey: ["migrations", migrationId, "repairs"],
    queryFn: () => listMigrationRepairs(migrationId),
    enabled: Boolean(migrationId),
    retry: false,
  });

  useEffect(() => {
    const reps = repairsQuery.data ?? [];
    if (reps.length > 0 && !reps.some((r) => r.repair_id === selectedRepairId)) {
      setSelectedRepairId(reps[0].repair_id);
    } else if (reps.length === 0) {
      setSelectedRepairId("");
    }
  }, [repairsQuery.data, selectedRepairId]);

  const diagnoseMut = useMutation({
    mutationFn: () => diagnoseVerificationFailures(verificationId, true),
    onSuccess: (items) => {
      notify({ title: `Analyzed ${items.length} verification failure(s)`, tone: "info" });
      queryClient.invalidateQueries({ queryKey: ["verifications", verificationId, "diagnoses"] });
    },
    onError: (err) => {
      notify({ title: "Diagnosis failed", message: err instanceof ApiRequestError ? err.message : "Error", tone: "error" });
    },
  });

  const proposeMut = useMutation({
    mutationFn: (diagnosisId: string) => proposeFixForDiagnosis(diagnosisId),
    onSuccess: (rep) => {
      notify({ title: `Repair ${rep.status} generated (Attempt ${rep.attempt_number})`, tone: "info" });
      setSelectedRepairId(rep.repair_id);
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "repairs"] });
    },
    onError: (err) => {
      notify({ title: "Patch proposal failed", message: err instanceof ApiRequestError ? err.message : "Error", tone: "error" });
    },
  });

  const approveMut = useMutation({
    mutationFn: (id: string) => approveRepair(id, "architect", reviewComment || "Approved after unified diff inspection"),
    onSuccess: (rep) => {
      notify({ title: `Repair ${rep.status}`, tone: "info" });
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "repairs"] });
    },
  });

  const rejectMut = useMutation({
    mutationFn: (id: string) => rejectRepair(id, "architect", reviewComment || "Rejected during review"),
    onSuccess: (rep) => {
      notify({ title: `Repair ${rep.status}`, tone: "warning" });
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "repairs"] });
    },
  });

  const applyMut = useMutation({
    mutationFn: (id: string) => applyRepair(id),
    onSuccess: (rep) => {
      notify({ title: `Patch applied (${rep.status})`, tone: "info" });
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "repairs"] });
    },
  });

  const validateMut = useMutation({
    mutationFn: (id: string) => validateRepair(id),
    onSuccess: (rep) => {
      notify({
        title: `Regression validation: ${rep.status}`,
        tone: rep.status === "REGRESSION_PASSED" ? "success" : "warning",
      });
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "repairs"] });
    },
  });

  const rollbackMut = useMutation({
    mutationFn: (id: string) => rollbackRepair(id, "architect", reviewComment || "Rolled back by reviewer"),
    onSuccess: (rep) => {
      notify({ title: `Repair ${rep.status}`, tone: "warning" });
      queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "repairs"] });
    },
  });

  const activeRepair = (repairsQuery.data ?? []).find((r) => r.repair_id === selectedRepairId) ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            M6 Bounded Remediation · Human Gate &amp; Patch Lineage
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
            AI Self-Healing Studio
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Evidence-backed M5 failure diagnosis, structured RCA, human-approved unified diffs, versioned patching, and regression delta validation.
          </p>
        </div>
        {activeRepair && (
          <StatusBadge label={activeRepair.status} variant={repairBadgeVariant(activeRepair.status)} dot />
        )}
      </div>

      <Panel title="Target Scope & Failure Diagnosis Trigger" description="Select migration and M5 verification run">
        <div className="flex flex-wrap items-end justify-between gap-3 text-xs">
          <div className="flex flex-wrap gap-3">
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
              Verification Run
              <select
                value={verificationId}
                onChange={(e) => setVerificationId(e.target.value)}
                className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-ink-primary"
              >
                <option value="">Select verification...</option>
                {(verificationsQuery.data?.runs ?? []).map((v) => (
                  <option key={v.verification_id} value={v.verification_id}>
                    v{v.version_number} ({v.verdict})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <button
            type="button"
            disabled={!verificationId || diagnoseMut.isPending}
            onClick={() => diagnoseMut.mutate()}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {diagnoseMut.isPending ? "Diagnosing..." : "Diagnose M5 Failures"}
          </button>
        </div>
      </Panel>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5 space-y-4">
          <Panel title="Failure Diagnoses & Root Cause Hypotheses" description="Evidence-linked M5 findings">
            {(diagnosesQuery.data ?? []).length === 0 ? (
              <EmptyState
                icon={Wrench}
                title="No Diagnoses Recorded"
                description="Trigger failure analysis on a failed or inconclusive verification run."
              />
            ) : (
              <div className="space-y-3">
                {(diagnosesQuery.data ?? []).map((d) => (
                  <div
                    key={d.diagnosis_id}
                    className="rounded-md border border-border bg-surface-elevated p-3 text-xs space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-ink-primary">
                        {d.test_code} · {d.program_id}
                      </span>
                      <StatusBadge label={d.failure_category} variant="danger" />
                    </div>
                    <div className="text-ink-secondary">{d.root_cause_hypothesis}</div>
                    {d.rca && (
                      <div className="text-[11px] text-ink-muted">
                        Proposed Fix: {d.rca.proposed_correction}
                      </div>
                    )}
                    <button
                      type="button"
                      disabled={proposeMut.isPending}
                      onClick={() => proposeMut.mutate(d.diagnosis_id)}
                      className="inline-flex items-center gap-1.5 rounded border border-border-strong bg-surface px-2.5 py-1 text-[11px] font-medium text-ink-primary hover:border-accent"
                    >
                      Propose Unified Patch
                    </button>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>

        <div className="lg:col-span-7 space-y-4">
          <Panel title="Patch Review, Human Gate & Regression Validation" description="Explicit approval required before creating new migration version">
            {!activeRepair ? (
              <div className="text-xs text-ink-muted">Select or propose a repair patch to inspect its unified diff.</div>
            ) : (
              <div className="space-y-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-mono font-semibold text-ink-primary">
                      Attempt {activeRepair.attempt_number}/{activeRepair.max_attempts} · {activeRepair.target_relative_path}
                    </div>
                    <div className="text-ink-secondary">{activeRepair.summary}</div>
                  </div>
                  <StatusBadge label={activeRepair.status} variant={repairBadgeVariant(activeRepair.status)} />
                </div>

                {activeRepair.patches[0] && (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted">
                      <span>Unified Diff (v{activeRepair.patches[0].patch_version})</span>
                      <span className="font-mono">
                        orig={activeRepair.patches[0].original_sha256.slice(0, 10)}... &rarr; patched={activeRepair.patches[0].patched_sha256.slice(0, 10)}...
                      </span>
                    </div>
                    <UnifiedDiffViewer
                      diff={activeRepair.patches[0].unified_diff}
                      title={`${activeRepair.target_relative_path} (Patch v${activeRepair.patches[0].patch_version})`}
                    />
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <StatusBadge label={`RISK: ${activeRepair.risk_level}`} variant={activeRepair.risk_level === "LOW" ? "info" : "warning"} />
                  {activeRepair.applied_migration_run_id && (
                    <StatusBadge label={`NEW VERSION ID: ${activeRepair.applied_migration_run_id.slice(0, 8)}`} variant="info" />
                  )}
                </div>

                {(activeRepair.approvals ?? []).length > 0 && (
                  <div className="space-y-1 rounded border border-border bg-canvas/50 p-2.5 text-[11px]">
                    <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                      Approval &amp; Review History
                    </div>
                    {activeRepair.approvals.map((app) => (
                      <div key={app.id} className="flex flex-wrap items-center justify-between gap-2 font-mono">
                        <span className="text-ink-primary">
                          {app.decision} by {app.reviewer}
                        </span>
                        <span className="text-ink-muted">{formatUtcTimestamp(app.created_at)}</span>
                      </div>
                    ))}
                  </div>
                )}

                {getCachedUser()?.role === "ENGINEER" && (
                  <Alert variant="warning" className="px-3 py-2">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    <AlertDescription className="mt-0 text-[11px] text-warning">
                      Separation-of-duties policy: patch approvals require an independent REVIEWER or ADMIN (self-approval blocked).
                    </AlertDescription>
                  </Alert>
                )}

                <div className="space-y-2 border-t border-border pt-3">
                  <input
                    type="text"
                    placeholder="Reviewer comment (optional)"
                    value={reviewComment}
                    onChange={(e) => setReviewComment(e.target.value)}
                    className="w-full rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary placeholder:text-ink-muted focus:border-accent focus:outline-none"
                  />

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={approveMut.isPending}
                      onClick={() => approveMut.mutate(activeRepair.repair_id)}
                      className="inline-flex items-center gap-1 rounded border border-verified/40 bg-verified/15 px-2.5 py-1.5 font-medium text-verified transition hover:bg-verified/25 disabled:opacity-40"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Approve Patch
                    </button>
                    <button
                      type="button"
                      disabled={rejectMut.isPending}
                      onClick={() => setPendingRejectId(activeRepair.repair_id)}
                      className="inline-flex items-center gap-1 rounded border border-danger/40 bg-danger/10 px-2.5 py-1.5 font-medium text-danger transition hover:bg-danger/20 disabled:opacity-40"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Reject
                    </button>
                    <button
                      type="button"
                      disabled={activeRepair.status !== "APPROVED" || applyMut.isPending}
                      onClick={() => applyMut.mutate(activeRepair.repair_id)}
                      className="inline-flex items-center gap-1 rounded bg-accent px-2.5 py-1.5 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Apply to New Version
                    </button>
                    <button
                      type="button"
                      disabled={!activeRepair.applied_migration_run_id || validateMut.isPending}
                      onClick={() => validateMut.mutate(activeRepair.repair_id)}
                      className="inline-flex items-center gap-1 rounded border border-border bg-surface-elevated px-2.5 py-1.5 font-medium text-ink-primary transition hover:border-border-strong disabled:opacity-40"
                    >
                      Validate Regression
                    </button>
                    <button
                      type="button"
                      disabled={rollbackMut.isPending}
                      onClick={() => rollbackMut.mutate(activeRepair.repair_id)}
                      className="inline-flex items-center gap-1 rounded border border-warning/40 bg-warning/10 px-2.5 py-1.5 font-medium text-warning transition hover:bg-warning/20 disabled:opacity-40"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Rollback
                    </button>
                  </div>
                </div>

                {activeRepair.regressions[0] && (
                  <div className="rounded border border-border bg-surface-elevated p-3 space-y-1">
                    <div className="font-medium text-ink-primary">Latest Post-Patch Regression Delta</div>
                    <div className="text-ink-secondary">{activeRepair.regressions[0].delta.summary}</div>
                    <div className="font-mono text-[11px] text-ink-muted">
                      Before: {activeRepair.regressions[0].delta.previous_passed} passed /{" "}
                      {activeRepair.regressions[0].delta.previous_failed} failed &rarr; After:{" "}
                      {activeRepair.regressions[0].delta.new_passed} passed /{" "}
                      {activeRepair.regressions[0].delta.new_failed} failed
                    </div>
                  </div>
                )}
              </div>
            )}
          </Panel>
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(pendingRejectId)}
        onOpenChange={(open) => {
          if (!open) setPendingRejectId(null);
        }}
        title="Reject Repair Patch Proposal"
        description="Rejecting this patch marks the repair candidate REJECTED in the audit ledger and keeps the baseline migration unchanged."
        confirmLabel="Confirm Reject"
        confirmVariant="danger"
        loading={rejectMut.isPending}
        onConfirm={() => {
          if (pendingRejectId) {
            rejectMut.mutate(pendingRejectId);
            setPendingRejectId(null);
          }
        }}
      />
    </div>
  );
}
