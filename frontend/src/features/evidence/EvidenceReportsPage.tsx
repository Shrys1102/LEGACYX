import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Container, Download, FileArchive, PackageCheck, ShieldCheck, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { LifecycleStateStrip } from "../../components/ui/LifecycleStateStrip";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { useWorkspace } from "../../hooks/useWorkspace";
import { listProjects } from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import {
  downloadEvidencePackage,
  fetchProjectTraceability,
  verifyAuditChain,
} from "../../services/auditService";
import { listMigrationArtifacts, listProjectMigrations } from "../../services/migrationService";
import { listMigrationVerifications } from "../../services/verificationService";

export function EvidenceReportsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { notify } = useNotifications();
  const { activeProjectId, setActiveProjectId } = useWorkspace();
  const sysInfoQuery = useSystemInfoQuery();

  const [projectId, setProjectId] = useState(
    searchParams.get("projectId") ?? activeProjectId ?? "",
  );
  const [migrationId, setMigrationId] = useState("");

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
  const activeMig = migrations.find((m) => m.migration_id === migrationId) ?? migrations[0] ?? null;

  const artifactsQuery = useQuery({
    queryKey: ["migrations", activeMig?.migration_id ?? "", "artifacts"],
    queryFn: () => listMigrationArtifacts(activeMig!.migration_id),
    enabled: Boolean(activeMig?.migration_id),
    retry: false,
  });

  const verificationsQuery = useQuery({
    queryKey: ["migrations", activeMig?.migration_id ?? "", "verifications"],
    queryFn: () => listMigrationVerifications(activeMig!.migration_id),
    enabled: Boolean(activeMig?.migration_id),
    retry: false,
  });

  const traceQuery = useQuery({
    queryKey: ["evidence", "traceability", projectId, activeMig?.migration_id ?? ""],
    queryFn: () => fetchProjectTraceability(projectId, activeMig?.migration_id),
    enabled: Boolean(projectId),
    retry: false,
  });

  const chainQuery = useQuery({
    queryKey: ["evidence", "verify", projectId],
    queryFn: () => verifyAuditChain(projectId || undefined),
    enabled: Boolean(projectId),
    retry: false,
  });

  const exportMut = useMutation({
    mutationFn: (format: "zip" | "json" | "html") =>
      downloadEvidencePackage(projectId, format, activeMig?.migration_id),
    onSuccess: (filename, fmt) => {
      notify({
        title: `Evidence ${fmt.toUpperCase()} downloaded`,
        message: `Saved ${filename} cleanly.`,
        tone: "success",
      });
    },
    onError: (err) => {
      notify({
        title: "Evidence export failed",
        message: err instanceof ApiRequestError ? err.message : "Export request denied or failed.",
        tone: "error",
      });
    },
  });

  const latestVer = verificationsQuery.data?.runs?.[0] ?? null;
  const compiled = activeMig?.compilation_status === "COMPILED";
  const verified =
    latestVer?.verdict === "VERIFIED_EQUIVALENT" ||
    latestVer?.verdict === "PASSED_WITH_COVERAGE_GAPS";
  const approved = activeMig?.approval_status === "APPROVED";
  const chainValid = Boolean(chainQuery.data?.valid);
  const releaseReady = compiled && verified && approved && chainValid;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink-primary">
            Evidence &amp; Reports
          </h1>
          <p className="mt-0.5 text-xs text-ink-secondary">
            Cryptographically checksummed compliance bundles, artifact SHA-256 manifests, and explicit release-gate readiness.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Evidence project"
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value);
              setActiveProjectId(e.target.value);
              setMigrationId("");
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

          <select
            aria-label="Evidence migration version"
            value={activeMig?.migration_id ?? ""}
            onChange={(e) => setMigrationId(e.target.value)}
            disabled={!projectId}
            className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-ink-primary"
          >
            {migrations.length === 0 ? (
              <option value="">No migrations</option>
            ) : (
              migrations.map((m) => (
                <option key={m.migration_id} value={m.migration_id}>
                  {m.version_tag} ({m.lifecycle_state})
                </option>
              ))
            )}
          </select>
        </div>
      </div>

      {!projectId ? (
        <EmptyState
          icon={FileArchive}
          title="Select a Project"
          description="Choose a project to export compliance ZIP/JSON/HTML evidence bundles and inspect release-gate readiness."
        />
      ) : traceQuery.isLoading ? (
        <LoadingState label="Assembling project evidence summary..." />
      ) : (
        <>
          {traceQuery.isError && (
            <ErrorBanner
              title="Evidence preview restricted or failed"
              message={
                traceQuery.error instanceof Error
                  ? traceQuery.error.message
                  : "Unable to query evidence summary."
              }
            />
          )}

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Panel
              title="Compliance Evidence Bundle Export"
              description="ZIP bundles include evidence_report.json, XSS-escaped evidence_report.html, manifest.json, and SHA256SUMS.txt (secrets never exported)"
              actions={
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={exportMut.isPending}
                    onClick={() => exportMut.mutate("zip")}
                    className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3 text-xs font-semibold text-accent-ink transition hover:opacity-90 disabled:opacity-40"
                  >
                    <Download className="h-3.5 w-3.5" /> Export ZIP Bundle
                  </button>
                  <button
                    type="button"
                    disabled={exportMut.isPending}
                    onClick={() => exportMut.mutate("json")}
                    className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
                  >
                    JSON
                  </button>
                  <button
                    type="button"
                    disabled={exportMut.isPending}
                    onClick={() => exportMut.mutate("html")}
                    className="rounded border border-border bg-surface-elevated px-2.5 py-1.5 text-xs font-medium text-ink-primary hover:border-border-strong"
                  >
                    HTML
                  </button>
                </div>
              }
            >
              <div className="space-y-3 text-xs">
                {traceQuery.data && (
                  <div className="space-y-2">
                    <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                      Distinct Non-Collapsed Lifecycle States
                    </div>
                    <LifecycleStateStrip activeStates={traceQuery.data.lifecycle_states} />
                  </div>
                )}
                {chainQuery.data && (
                  <div className="flex items-center justify-between rounded border border-border bg-canvas/60 px-3 py-2">
                    <span className="flex items-center gap-2 text-ink-secondary">
                      <ShieldCheck className="h-4 w-4 text-accent" /> Audit Ledger Integrity
                    </span>
                    <StatusBadge
                      label={`${chainQuery.data.status} (${chainQuery.data.verified_events}/${chainQuery.data.total_events})`}
                      variant={chainQuery.data.valid ? "success" : "danger"}
                    />
                  </div>
                )}
              </div>
            </Panel>

            <Panel
              title="Release Gate & Deployment Readiness"
              description="Release requires sandboxed compilation, differential verification, human architect approval, and verified audit ledger"
              actions={
                <StatusBadge
                  label={releaseReady ? "RELEASE GATE PASSED" : "GATE INCOMPLETE"}
                  variant={releaseReady ? "success" : "warning"}
                />
              }
            >
              <div className="space-y-2 text-xs">
                {[
                  { label: "1. Java 21 Compilation (Sandbox)", ok: compiled, detail: activeMig?.compilation_status ?? "NONE" },
                  { label: "2. Differential Verification (COBOL vs Java)", ok: verified, detail: latestVer?.verdict ?? "NOT_VERIFIED" },
                  { label: "3. Human Architect Approval", ok: approved, detail: activeMig?.approval_status ?? "PENDING" },
                  { label: "4. SHA-256 Audit Chain Integrity", ok: chainValid, detail: chainQuery.data?.status ?? "UNKNOWN" },
                ].map((gate) => (
                  <div
                    key={gate.label}
                    className="flex items-center justify-between rounded border border-border bg-canvas/50 px-3 py-2"
                  >
                    <span className="flex items-center gap-2 text-ink-primary">
                      {gate.ok ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-verified" />
                      ) : (
                        <ShieldAlert className="h-3.5 w-3.5 text-warning" />
                      )}
                      {gate.label}
                    </span>
                    <StatusBadge label={gate.detail} variant={gate.ok ? "success" : "warning"} />
                  </div>
                ))}

                <div className="flex items-center justify-between pt-2 text-[11px] text-ink-muted">
                  <span className="flex items-center gap-1.5">
                    <Container className="h-3.5 w-3.5" />
                    Schema: {(sysInfoQuery.data?.schema_status?.current_heads ?? []).join(", ") || "unknown"}
                  </span>
                  <Link to="/traceability" className="text-accent hover:underline">
                    Inspect Traceability &rarr;
                  </Link>
                </div>
              </div>
            </Panel>
          </div>

          <Panel
            title={`Generated Artifact SHA-256 Manifest (${artifactsQuery.data?.total ?? 0})`}
            description="Cryptographic artifact digests packaged in evidence bundles"
          >
            {(artifactsQuery.data?.items ?? []).length === 0 ? (
              <EmptyState
                icon={PackageCheck}
                title="No Generated Artifacts in Selected Scope"
                description="Generate a Java 21 migration in Migration Studio to inspect its artifact manifest and SHA-256 checksums."
              />
            ) : (
              <div className="overflow-x-auto text-xs">
                <table className="w-full border-collapse text-left">
                  <thead>
                    <tr className="border-b border-border text-ink-secondary">
                      <th className="py-2 pr-3 font-medium">Path</th>
                      <th className="py-2 pr-3 font-medium">Type</th>
                      <th className="py-2 pr-3 font-medium">Compile</th>
                      <th className="py-2 pr-3 font-medium">Approval</th>
                      <th className="py-2 font-medium">SHA-256</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60 font-mono text-[11px]">
                    {(artifactsQuery.data?.items ?? []).map((art) => (
                      <tr key={art.id}>
                        <td className="py-2 pr-3 text-ink-primary">{art.relative_path}</td>
                        <td className="py-2 pr-3 text-ink-muted">{art.artifact_type}</td>
                        <td className="py-2 pr-3">
                          <StatusBadge
                            label={art.compile_status}
                            variant={art.compile_status === "COMPILED" ? "success" : "neutral"}
                          />
                        </td>
                        <td className="py-2 pr-3 text-ink-secondary">{art.approval_status}</td>
                        <td className="py-2 text-ink-muted">{art.sha256}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </div>
  );
}
