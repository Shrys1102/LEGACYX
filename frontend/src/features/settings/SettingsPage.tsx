import { useQuery } from "@tanstack/react-query";
import { Bell, Cpu, Database, HardDrive, Lock, Moon, PanelLeft, ShieldCheck, Sun, Wrench } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { Tabs } from "../../components/ui/Tabs";
import { useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { useWorkspace } from "../../hooks/useWorkspace";
import { API_BASE_URL, getAuthToken } from "../../services/apiClient";
import { getVerificationPreflight } from "../../services/verificationService";

type SettingsSection =
  | "all"
  | "appearance"
  | "workspace"
  | "environment"
  | "integrations"
  | "security"
  | "notifications";

export function SettingsPage() {
  const { data, isLoading, isError, error, refetch } = useSystemInfoQuery();
  const { data: preflight } = useQuery({
    queryKey: ["verifications", "preflight"],
    queryFn: getVerificationPreflight,
    retry: false,
  });
  const {
    theme,
    toggleTheme,
    activeProjectId,
    sidebarCollapsed,
    toggleSidebarCollapsed,
    setCommandOpen,
  } = useWorkspace();
  const [section, setSection] = useState<SettingsSection>("all");
  const hasSession = Boolean(getAuthToken());

  const show = (key: Exclude<SettingsSection, "all">) => section === "all" || section === key;

  return (
    <div className="space-y-6">
      <div className="border-b border-border pb-4">
        <div className="font-mono text-[10px] uppercase tracking-[0.12em] text-ink-muted">
          Control Plane · Workstation Preferences &amp; Telemetry
        </div>
        <h1 className="mt-1 text-2xl font-semibold tracking-[-0.025em] text-ink-primary">
          Settings &amp; Environment
        </h1>
        <p className="mt-0.5 text-xs text-ink-secondary">
          Live environment configuration, AI provider readiness, security posture, and local compiler/container availability.
        </p>
      </div>

      <Tabs
        ariaLabel="Settings sections"
        value={section}
        onChange={setSection}
        items={[
          { key: "all", label: "All Sections" },
          { key: "appearance", label: "Appearance" },
          { key: "workspace", label: "Workspace" },
          { key: "environment", label: "Environment" },
          { key: "integrations", label: "Integrations" },
          { key: "security", label: "Security" },
          { key: "notifications", label: "Notifications" },
        ]}
      />

      {isError && (
        <ErrorBanner
          title="Unable to Load Backend Environment Info"
          message={(error as Error)?.message || "Backend API did not respond."}
          onRetry={() => void refetch()}
        />
      )}

      {isLoading && <LoadingState label="Querying environment telemetry..." />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {show("appearance") && (
          <Panel
            title="Appearance"
            description="Dual-theme design system tokens and motion accessibility"
          >
            <dl className="divide-y divide-border text-xs">
              <div className="flex items-center justify-between py-2.5">
                <div>
                  <dt className="font-medium text-ink-primary">Color Theme</dt>
                  <dd className="text-[11px] text-ink-muted">
                    Graphite Dark (#101216) or Porcelain Light (#F8F6F1)
                  </dd>
                </div>
                <button
                  type="button"
                  onClick={toggleTheme}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border-strong bg-surface-elevated px-3 py-1.5 font-mono text-[11px] font-medium text-ink-primary transition hover:border-accent"
                >
                  {theme === "dark" ? <Moon className="h-3.5 w-3.5 text-accent" /> : <Sun className="h-3.5 w-3.5 text-accent" />}
                  {theme === "dark" ? "Graphite Dark" : "Porcelain Light"}
                </button>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-ink-secondary">Reduced Motion Policy</dt>
                <dd className="font-mono text-[11px] text-ink-primary">OS prefers-reduced-motion</dd>
              </div>
            </dl>
          </Panel>
        )}

        {show("workspace") && (
          <Panel
            title="Workspace"
            description="Active modernization context and navigation chrome layout"
          >
            <dl className="divide-y divide-border text-xs">
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-ink-secondary">Active Project ID</dt>
                <dd className="font-mono text-[11px] text-ink-primary">
                  {activeProjectId || "None selected"}
                </dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-ink-secondary">Navigation Rail Mode</dt>
                <dd>
                  <button
                    type="button"
                    onClick={toggleSidebarCollapsed}
                    className="inline-flex items-center gap-1.5 rounded-md border border-border bg-canvas px-2.5 py-1 font-mono text-[11px] text-ink-primary hover:border-border-strong"
                  >
                    <PanelLeft className="h-3.5 w-3.5 text-accent" />
                    {sidebarCollapsed ? "Collapsed (64px)" : "Expanded (220px)"}
                  </button>
                </dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="text-ink-secondary">Quick Navigation</dt>
                <dd>
                  <button
                    type="button"
                    onClick={() => setCommandOpen(true)}
                    className="rounded border border-border bg-canvas px-2.5 py-1 font-mono text-[11px] text-ink-primary hover:border-accent"
                  >
                    Open Command Palette (⌘K)
                  </button>
                </dd>
              </div>
            </dl>
          </Panel>
        )}

        {show("environment") && data && (
          <>
            <Panel
              title="Environment &amp; Persistence"
              description="Runtime control-plane configuration, schema migration head, and filesystem storage"
            >
              <dl className="divide-y divide-border text-xs">
                <div className="flex justify-between py-2">
                  <dt className="text-ink-secondary">Service / Version</dt>
                  <dd className="font-mono text-ink-primary">
                    {data.service} v{data.version} ({data.environment})
                  </dd>
                </div>
                <div className="flex justify-between py-2">
                  <dt className="text-ink-secondary">Frontend API Target</dt>
                  <dd className="font-mono text-ink-primary">{API_BASE_URL || "(same-origin)"}</dd>
                </div>
                <div className="flex items-center justify-between py-2">
                  <dt className="flex items-center gap-1.5 text-ink-secondary">
                    <Database className="h-3.5 w-3.5" /> PostgreSQL
                  </dt>
                  <dd>
                    <StatusBadge
                      label={data.database.status.toUpperCase()}
                      variant={
                        data.database.status === "connected"
                          ? "success"
                          : data.database.status === "not_configured"
                            ? "warning"
                            : "danger"
                      }
                    />
                  </dd>
                </div>
                {data.schema_status && (
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-secondary">Alembic Schema</dt>
                    <dd className="font-mono text-ink-primary">
                      {data.schema_status.current_heads.join(", ") || data.schema_status.status}
                    </dd>
                  </div>
                )}
                <div className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <dt className="flex items-center gap-1.5 text-ink-secondary">
                    <HardDrive className="h-3.5 w-3.5 shrink-0" /> Upload / Generated Dirs
                  </dt>
                  <dd className="break-all font-mono text-[11px] text-ink-primary">
                    {data.storage.upload_dir} | {data.storage.generated_dir}
                  </dd>
                </div>
              </dl>
            </Panel>

            <Panel
              title="Host Toolchain Status"
              description="Live binary availability detected on the backend host"
            >
              <div className="divide-y divide-border text-xs">
                {[
                  { label: "GnuCOBOL (cobc)", ok: data.tooling.gnucobol_available, path: data.tooling.gnucobol_path },
                  { label: "Java 21 (java)", ok: data.tooling.java_available, path: data.tooling.java_path },
                  { label: "Apache Maven (mvn)", ok: data.tooling.maven_available, path: data.tooling.maven_path },
                  { label: "Docker Engine", ok: data.tooling.docker_available, path: data.tooling.docker_path },
                ].map((tool) => (
                  <div key={tool.label} className="flex items-center justify-between py-2.5">
                    <div>
                      <div className="flex items-center gap-1.5 font-medium text-ink-primary">
                        <Wrench className="h-3.5 w-3.5 text-ink-muted" />
                        {tool.label}
                      </div>
                      {tool.path && (
                        <div className="mt-0.5 font-mono text-[10px] text-ink-muted">{tool.path}</div>
                      )}
                    </div>
                    <StatusBadge
                      label={tool.ok ? "AVAILABLE" : "MISSING"}
                      variant={tool.ok ? "success" : "warning"}
                    />
                  </div>
                ))}
              </div>
            </Panel>
          </>
        )}

        {show("integrations") && data && (
          <Panel
            title="Integrations &amp; AI Orchestration"
            description="Configured strictly via backend environment variables (keys never exposed)"
            actions={
              <StatusBadge
                label={data.llm.configured ? "LLM READY" : "DETERMINISTIC ONLY"}
                variant={data.llm.configured ? "success" : "warning"}
              />
            }
          >
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-md border border-border bg-canvas/60 p-3">
                <span className="flex items-center gap-2 text-ink-secondary">
                  <Cpu className="h-4 w-4" /> AI Provider
                </span>
                <span className="font-mono text-ink-primary">{data.llm.provider}</span>
              </div>
              <div className="flex items-center justify-between rounded-md border border-border bg-canvas/60 p-3">
                <span className="text-ink-secondary">Model</span>
                <span className="font-mono text-ink-primary">{data.llm.model ?? "—"}</span>
              </div>
              <div className="flex items-center justify-between rounded-md border border-border bg-canvas/60 p-3">
                <span className="text-ink-secondary">Verification Sandboxes</span>
                <StatusBadge
                  label={preflight?.sandbox_ready ? "SANDBOXES READY" : preflight?.overall_status ?? "CHECKING"}
                  variant={preflight?.sandbox_ready ? "success" : "warning"}
                />
              </div>
              <p className="text-[11px] leading-relaxed text-ink-muted">
                Configure <code className="font-mono text-ink-secondary">LLM_PROVIDER</code>,{" "}
                <code className="font-mono text-ink-secondary">LLM_MODEL</code>, and{" "}
                <code className="font-mono text-ink-secondary">LLM_API_KEY</code> in{" "}
                <code className="font-mono text-ink-secondary">.env</code> when AI enrichment is desired.
              </p>
            </div>
          </Panel>
        )}

        {show("security") && (
          <Panel
            title="Security &amp; Session Posture"
            description="Authentication transport, separation-of-duties boundaries, and audit retention"
          >
            <dl className="divide-y divide-border text-xs">
              <div className="flex items-center justify-between py-2.5">
                <dt className="flex items-center gap-1.5 text-ink-secondary">
                  <Lock className="h-3.5 w-3.5" /> Browser Token Store
                </dt>
                <dd>
                  <StatusBadge
                    label={hasSession ? "SESSION ACTIVE" : "SIGNED OUT"}
                    variant={hasSession ? "success" : "neutral"}
                  />
                </dd>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <dt className="flex items-center gap-1.5 text-ink-secondary">
                  <ShieldCheck className="h-3.5 w-3.5" /> Sandbox Execution Policy
                </dt>
                <dd className="font-mono text-[11px] text-ink-primary">Host execution blocked</dd>
              </div>
              {data?.retention && (
                <div className="flex justify-between py-2.5">
                  <dt className="text-ink-secondary">Retention Policy</dt>
                  <dd className="font-mono text-ink-muted">
                    {data.retention.artifact_retention_days}d artifacts · {data.retention.audit_retention_days}d audit
                  </dd>
                </div>
              )}
              <div className="pt-2.5">
                <Link to="/profile" className="text-xs font-medium text-accent hover:underline">
                  Manage Session &amp; RBAC Identity &rarr;
                </Link>
              </div>
            </dl>
          </Panel>
        )}

        {show("notifications") && (
          <Panel
            title="Notifications &amp; Alert Delivery"
            description="In-app engineering toast feedback and real-time preflight warning policy"
          >
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-md border border-border bg-canvas/60 p-3">
                <span className="flex items-center gap-2 text-ink-secondary">
                  <Bell className="h-4 w-4 text-accent" /> Mutation &amp; Pipeline Alerts
                </span>
                <StatusBadge label="IN-APP TOASTS ACTIVE" variant="info" />
              </div>
              <p className="text-[11px] leading-relaxed text-ink-muted">
                All uploads, static analysis runs, Java 21 builds, verification runs, and RBAC errors report immediate non-blocking notifications with exact backend messages. Unconfigured services remain visible cleanly without suppression.
              </p>
            </div>
          </Panel>
        )}
      </div>
    </div>
  );
}
