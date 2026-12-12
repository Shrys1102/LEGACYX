import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertOctagon,
  ArrowRight,
  CheckCircle2,
  FlaskConical,
  HelpCircle,
  Sparkles,
  Wrench,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { LoadingState } from "../../components/shared/LoadingState";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useWorkspace } from "../../hooks/useWorkspace";
import { listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import { listProjectMigrations } from "../../services/migrationService";
import {
  diagnoseVerificationFailures,
  listVerificationDiagnoses,
  proposeFixForDiagnosis,
} from "../../services/repairService";
import { listMigrationVerifications } from "../../services/verificationService";

function riskVariant(risk: string | undefined): "success" | "warning" | "danger" | "info" {
  if (risk === "CRITICAL" || risk === "HIGH") return "danger";
  if (risk === "MEDIUM") return "warning";
  return "info";
}

export function FailureAnalysisPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { activeProjectId, setActiveProjectId } = useWorkspace();

  const [projectId, setProjectId] = useState(
    searchParams.get("projectId") ?? activeProjectId ?? "",
  );
  const [migrationId, setMigrationId] = useState("");
  const [verificationId, setVerificationId] = useState("");
  const [selectedDiagnosisId, setSelectedDiagnosisId] = useState("");
  const [enableAiRca, setEnableAiRca] = useState(true);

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

  useEffect(() => {
    if (migrations.length > 0 && !migrations.some((m) => m.migration_id === migrationId)) {
      setMigrationId(migrations[0].migration_id);
    } else if (migrations.length === 0) {
      setMigrationId("");
    }
  }, [migrations, migrationId]);

  const verificationsQuery = useQuery({
    queryKey: ["migrations", migrationId, "verifications"],
    queryFn: () => listMigrationVerifications(migrationId),
    enabled: Boolean(migrationId),
    retry: false,
  });
  const runs = verificationsQuery.data?.runs ?? [];

  useEffect(() => {
    if (runs.length > 0 && !runs.some((v) => v.verification_id === verificationId)) {
      const failedRun = runs.find((v) => v.failed_cases > 0) ?? runs[0];
      setVerificationId(failedRun.verification_id);
    } else if (runs.length === 0) {
      setVerificationId("");
    }
  }, [runs, verificationId]);

  const diagnosesQuery = useQuery({
    queryKey: ["verifications", verificationId, "diagnoses"],
    queryFn: () => listVerificationDiagnoses(verificationId),
    enabled: Boolean(verificationId),
    retry: false,
  });
  const diagnoses = Array.isArray(diagnosesQuery.data) ? diagnosesQuery.data : [];

  useEffect(() => {
    if (diagnoses.length > 0 && !diagnoses.some((d) => d.diagnosis_id === selectedDiagnosisId)) {
      setSelectedDiagnosisId(diagnoses[0].diagnosis_id);
    } else if (diagnoses.length === 0) {
      setSelectedDiagnosisId("");
    }
  }, [diagnoses, selectedDiagnosisId]);

  const activeDiag =
    diagnoses.find((d) => d.diagnosis_id === selectedDiagnosisId) ?? diagnoses[0] ?? null;

  const diagnoseMut = useMutation({
    mutationFn: () => diagnoseVerificationFailures(verificationId, enableAiRca),
    onSuccess: async (rows) => {
      await queryClient.invalidateQueries({ queryKey: ["verifications", verificationId, "diagnoses"] });
      notify({ title: `Completed ${rows.length} failure analysis hypothesis`, tone: "info" });
    },
    onError: (err) => {
      notify({
        title: "Failure analysis failed",
        message: err instanceof ApiRequestError ? err.message : "Unable to run RCA.",
        tone: "error",
      });
    },
  });

  const proposeMut = useMutation({
    mutationFn: (diagId: string) => proposeFixForDiagnosis(diagId),
    onSuccess: async (repair) => {
      await queryClient.invalidateQueries({ queryKey: ["migrations", migrationId, "repairs"] });
      notify({
        title: `Repair proposal ${repair.repair_id.slice(0, 8)} ready`,
        message: "Inspect unified diff & approve in Repair Center.",
        tone: "success",
      });
      navigate(`/repairs?projectId=${projectId}`);
    },
    onError: (err) => {
      notify({
        title: "Repair proposal failed",
        message: err instanceof ApiRequestError ? err.message : "Error",
        tone: "error",
      });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
            M6 Diagnostic Triage · Evidence vs Hypothesis
          </div>
          <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
            Failure Analysis &amp; AI RCA Hypotheses
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Evidence-backed triage separating unconfirmed AI hypotheses from post-regression verified root causes.
          </p>
        </div>

        <Link
          to={projectId ? `/repairs?projectId=${projectId}` : "/repairs"}
          className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border-strong bg-surface px-3 text-xs font-medium text-ink-primary transition hover:border-accent"
        >
          Open Repair Center <ArrowRight className="h-3.5 w-3.5 text-accent" />
        </Link>
      </div>

      <Panel
        title="Target Scope & Diagnosis Controls"
        description="Select a verification run containing COBOL vs Java mismatches"
      >
        <div className="flex flex-wrap items-end justify-between gap-3 text-xs">
          <div className="flex flex-wrap gap-3">
            <label className="flex flex-col gap-1 text-ink-muted">
              Project
              <select
                value={projectId}
                onChange={(e) => {
                  setProjectId(e.target.value);
                  setActiveProjectId(e.target.value);
                  setSearchParams({ projectId: e.target.value }, { replace: true });
                }}
                className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-ink-primary"
              >
                <option value="">Select project...</option>
                {projects.map((p) => (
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
                {migrations.map((m) => (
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
                {runs.map((v) => (
                  <option key={v.verification_id} value={v.verification_id}>
                    v{v.version_number} ({v.verdict} · {v.failed_cases} failed)
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-1.5 text-ink-secondary">
              <input
                type="checkbox"
                checked={enableAiRca}
                onChange={(e) => setEnableAiRca(e.target.checked)}
              />
              Enable Hybrid AI RCA
            </label>
            <button
              type="button"
              disabled={!verificationId || diagnoseMut.isPending}
              onClick={() => diagnoseMut.mutate()}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {diagnoseMut.isPending ? "Analyzing Failures..." : "Run Failure Analysis"}
            </button>
          </div>
        </div>
      </Panel>

      {diagnosesQuery.isLoading ? (
        <LoadingState label="Loading structured failure diagnoses..." />
      ) : diagnoses.length === 0 ? (
        <Panel title="Failure Diagnoses">
          <EmptyState
            icon={AlertOctagon}
            title="No Failure Diagnoses Found"
            description="Select a failed verification run and click Run Failure Analysis to extract structured evidence, COBOL/Java links, and root-cause hypotheses."
          />
        </Panel>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-4">
            <Panel title={`Detected Failures (${diagnoses.length})`}>
              <div className="space-y-2 text-xs">
                {diagnoses.map((d) => {
                  const selected = activeDiag?.diagnosis_id === d.diagnosis_id;
                  return (
                    <button
                      key={d.diagnosis_id}
                      type="button"
                      onClick={() => setSelectedDiagnosisId(d.diagnosis_id)}
                      className={`w-full rounded-md border p-3 text-left transition ${
                        selected
                          ? "border-accent bg-accent-subtle"
                          : "border-border bg-canvas/50 hover:border-border-strong"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-ink-primary">
                          {d.test_code} &middot; {d.program_id}
                        </span>
                        <StatusBadge label={d.failure_category} variant="danger" />
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <StatusBadge
                          label={d.is_hypothesis ? "HYPOTHESIS ONLY" : "CONFIRMED"}
                          variant={d.is_hypothesis ? "warning" : "success"}
                        />
                        <span className="font-mono text-[11px] text-ink-muted">
                          {(d.confidence * 100).toFixed(0)}% conf
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </Panel>
          </div>

          <div className="lg:col-span-8">
            {activeDiag && (
              <Panel
                title={`Diagnosis Inspector — ${activeDiag.test_code} (${activeDiag.program_id})`}
                description={`Mode: ${activeDiag.generation_mode} · Status: ${activeDiag.diagnosis_status}`}
                actions={
                  <button
                    type="button"
                    disabled={proposeMut.isPending}
                    onClick={() => proposeMut.mutate(activeDiag.diagnosis_id)}
                    className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3.5 text-xs font-medium text-accent-ink transition hover:opacity-90 disabled:opacity-40"
                  >
                    <Wrench className="h-3.5 w-3.5" />
                    {proposeMut.isPending ? "Generating Diff..." : "Propose Repair Diff"}
                  </button>
                }
              >
                <div className="space-y-4 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge label={activeDiag.failure_category} variant="danger" />
                    {activeDiag.is_hypothesis || !(activeDiag.rca?.is_confirmed) ? (
                      <span className="inline-flex items-center gap-1 rounded border border-warning/40 bg-warning/10 px-2.5 py-0.5 font-mono text-[11px] font-medium text-warning">
                        <HelpCircle className="h-3 w-3" /> UNCONFIRMED AI/RCA HYPOTHESIS — REQUIRES REGRESSION PROOF
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded border border-verified/40 bg-verified/10 px-2.5 py-0.5 font-mono text-[11px] font-medium text-verified">
                        <CheckCircle2 className="h-3 w-3" /> REGRESSION CONFIRMED
                      </span>
                    )}
                    {activeDiag.rca && (
                      <StatusBadge
                        label={`RISK: ${activeDiag.rca.risk_level}`}
                        variant={riskVariant(activeDiag.rca.risk_level)}
                      />
                    )}
                  </div>

                  <div className="rounded-md border border-border bg-canvas/50 p-3">
                    <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                      Root-Cause Hypothesis
                    </div>
                    <p className="mt-1 text-ink-primary leading-relaxed">
                      {activeDiag.rca?.suspected_root_cause || activeDiag.root_cause_hypothesis}
                    </p>
                    {activeDiag.rca?.confidence_methodology && (
                      <p className="mt-1.5 text-[11px] text-ink-muted">
                        Confidence ({(activeDiag.confidence * 100).toFixed(0)}%):{" "}
                        {activeDiag.rca.confidence_methodology}
                      </p>
                    )}
                  </div>

                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-md border border-verified/30 bg-canvas p-3">
                      <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                        COBOL Observed Output
                      </div>
                      <pre className="mt-1.5 overflow-x-auto font-mono text-[11px] text-verified">
                        {activeDiag.original_output || "(empty)"}
                      </pre>
                    </div>
                    <div className="rounded-md border border-danger/30 bg-canvas p-3">
                      <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                        Java Observed Output
                      </div>
                      <pre className="mt-1.5 overflow-x-auto font-mono text-[11px] text-danger">
                        {activeDiag.generated_output || "(empty)"}
                      </pre>
                    </div>
                  </div>

                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-md border border-border bg-surface-elevated p-3 space-y-1">
                      <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                        Affected Source &amp; Java Traceability
                      </div>
                      <div className="font-mono text-[11px] text-ink-primary">
                        COBOL Refs: {activeDiag.cobol_source_refs.join(", ") || "—"}
                      </div>
                      <div className="font-mono text-[11px] text-ink-secondary">
                        Target Hint: {activeDiag.rca?.target_file_hint || "Resolved from Migration IR"}
                      </div>
                      <div className="font-mono text-[11px] text-ink-muted">
                        IR Nodes: {activeDiag.analysis?.ir_node_ids.join(", ") || "—"}
                      </div>
                    </div>

                    <div className="rounded-md border border-border bg-surface-elevated p-3 space-y-1">
                      <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                        Suggested Correction &amp; Required Regressions
                      </div>
                      <div className="text-ink-primary">
                        {activeDiag.rca?.proposed_correction || activeDiag.evidence_summary}
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1.5 pt-1">
                        {(activeDiag.rca?.required_regression_tests ?? [activeDiag.test_code]).map((tc) => (
                          <span
                            key={tc}
                            className="inline-flex items-center gap-1 rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[10px] text-ink-secondary"
                          >
                            <FlaskConical className="h-3 w-3 text-accent" /> {tc}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              </Panel>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
