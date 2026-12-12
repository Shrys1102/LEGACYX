import * as Dialog from "@radix-ui/react-dialog";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  FolderKanban,
  FolderPlus,
  Shield,
  TerminalSquare,
  X,
} from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { EmptyState } from "../../components/shared/EmptyState";
import { ErrorBanner } from "../../components/shared/ErrorBanner";
import { LoadingState } from "../../components/shared/LoadingState";
import { Button } from "../../components/ui/Button";
import { DataTable, type DataColumn } from "../../components/ui/DataTable";
import { Input, SearchField, Select } from "../../components/ui/FormControls";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useNotifications } from "../../hooks/useNotifications";
import { useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { useWorkspace } from "../../hooks/useWorkspace";
import {
  createProject,
  listProjectSources,
  listProjects,
} from "../../services/analysisService";
import { ApiRequestError } from "../../services/apiClient";
import { fetchAuditEvents } from "../../services/auditService";
import { listProjectMigrations } from "../../services/migrationService";
import { listMigrationVerifications } from "../../services/verificationService";
import type { ProjectItem } from "../../types/analysis";
import { formatUtcTimestamp } from "../../utils/format";

const PAGE_SIZE = 10;

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { data: sysInfo } = useSystemInfoQuery();
  const { activeProjectId, setActiveProjectId } = useWorkspace();
  const dbReady = sysInfo?.database.status === "connected";

  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [cobolFormat, setCobolFormat] = useState<"auto" | "fixed" | "free">("auto");

  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [formatFilter, setFormatFilter] = useState("");
  const [sortBy, setSortBy] = useState<"newest" | "name" | "files">("newest");
  const [page, setPage] = useState(1);
  const [inspectedId, setInspectedId] = useState<string>(activeProjectId);

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
    retry: false,
  });

  const projects = Array.isArray(projectsQuery.data) ? projectsQuery.data : [];

  const createMutation = useMutation({
    mutationFn: createProject,
    onSuccess: async (proj) => {
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      setName("");
      setDescription("");
      setCreateOpen(false);
      setInspectedId(proj.id);
      setActiveProjectId(proj.id);
      notify({ title: "Project created", message: proj.name, tone: "success" });
    },
    onError: (err) => {
      notify({ title: "Failed to create project", message: (err as Error).message, tone: "error" });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    createMutation.mutate({
      name: name.trim(),
      description: description.trim() || undefined,
      cobol_format: cobolFormat,
    });
  };

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = projects.filter((p) => {
      if (statusFilter && p.status !== statusFilter) return false;
      if (formatFilter && p.cobol_format !== formatFilter) return false;
      if (q && !p.name.toLowerCase().includes(q) && !p.id.toLowerCase().includes(q)) return false;
      return true;
    });
    return [...list].sort((a, b) => {
      if (sortBy === "name") return a.name.localeCompare(b.name);
      if (sortBy === "files") return b.files_count - a.files_count;
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }, [projects, searchQuery, statusFilter, formatFilter, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pagedProjects = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const inspectedProject =
    projects.find((p) => p.id === inspectedId) ?? pagedProjects[0] ?? projects[0] ?? null;
  const activeInspectId = inspectedProject?.id ?? "";

  const sourcesQuery = useQuery({
    queryKey: ["projects", activeInspectId, "sources"],
    queryFn: () => listProjectSources(activeInspectId),
    enabled: Boolean(activeInspectId),
    retry: false,
  });

  const migrationsQuery = useQuery({
    queryKey: ["projects", activeInspectId, "migrations"],
    queryFn: () => listProjectMigrations(activeInspectId),
    enabled: Boolean(activeInspectId),
    retry: false,
  });

  const latestMig = Array.isArray(migrationsQuery.data) ? migrationsQuery.data[0] : undefined;
  const verQuery = useQuery({
    queryKey: ["migrations", latestMig?.migration_id ?? "", "verifications"],
    queryFn: () => listMigrationVerifications(latestMig!.migration_id),
    enabled: Boolean(latestMig?.migration_id),
    retry: false,
  });

  const auditQuery = useQuery({
    queryKey: ["audit", "events", "project-detail", activeInspectId],
    queryFn: () => fetchAuditEvents({ project_id: activeInspectId, limit: 6 }),
    enabled: Boolean(activeInspectId),
    retry: false,
  });

  const dbUnavailable =
    projectsQuery.error instanceof ApiRequestError && projectsQuery.error.status === 503;
  const uniqueStatuses = Array.from(new Set(projects.map((p) => p.status)));

  const columns: DataColumn<ProjectItem>[] = [
    {
      key: "name",
      header: "Workspace",
      render: (proj) => (
        <div>
          <div className="font-medium text-ink-primary">{proj.name}</div>
          <div className="mt-0.5 font-mono text-[10px] text-ink-muted">
            {proj.id.slice(0, 12)}
            {proj.description ? ` · ${proj.description}` : ""}
          </div>
        </div>
      ),
    },
    {
      key: "lang",
      header: "Format",
      render: (proj) => (
        <span className="font-mono text-[11px] text-ink-secondary">
          COBOL ({proj.cobol_format.toUpperCase()}) &rarr; Java 21
        </span>
      ),
    },
    {
      key: "stage",
      header: "Stage",
      render: (proj) => <StatusBadge label={proj.status} variant="info" />,
    },
    {
      key: "counts",
      header: "Prog / Cpy",
      align: "right",
      render: (proj) => (
        <span className="font-mono tabular-nums text-ink-primary">
          {proj.programs_count} / {proj.copybooks_count}
        </span>
      ),
    },
    {
      key: "updated",
      header: "Last Activity",
      render: (proj) => (
        <span className="font-mono text-[11px] text-ink-muted tabular-nums">
          {formatUtcTimestamp(proj.updated_at || proj.created_at)}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6 pb-6">
      <PageHeader
        kicker="Portfolio · Owner-Isolated RBAC"
        title="Projects"
        subtitle="Modernization workspaces, source manifests, immutable migration versions, and verification telemetry."
        actions={
          <>
            <StatusBadge
              label={dbReady ? "POSTGRES READY" : "DB UNCONFIGURED"}
              variant={dbReady ? "success" : "warning"}
              dot
            />
            <Button
              variant="primary"
              disabled={dbUnavailable}
              onClick={() => setCreateOpen(true)}
            >
              <FolderPlus className="h-3.5 w-3.5" />
              New Workspace
            </Button>
          </>
        }
      />

      {dbUnavailable && (
        <ErrorBanner
          title="PostgreSQL Persistence Not Configured"
          message={(projectsQuery.error as Error).message}
          onRetry={() => void projectsQuery.refetch()}
        />
      )}

      {/* Search, Filter & Sort Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <SearchField
            wrapperClassName="w-64"
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setPage(1);
            }}
            placeholder="Search workspace name or UUID..."
          />
          <Select
            aria-label="Filter projects by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="w-44"
          >
            <option value="">All Lifecycle Stages</option>
            {uniqueStatuses.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Filter projects by COBOL format"
            value={formatFilter}
            onChange={(e) => {
              setFormatFilter(e.target.value);
              setPage(1);
            }}
            className="w-36"
          >
            <option value="">All Formats</option>
            <option value="auto">Auto</option>
            <option value="fixed">Fixed</option>
            <option value="free">Free</option>
          </Select>
          <Select
            aria-label="Sort projects"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as "newest" | "name" | "files")}
            className="w-40"
          >
            <option value="newest">Sort: Newest</option>
            <option value="name">Sort: Name (A–Z)</option>
            <option value="files">Sort: Source Files</option>
          </Select>
        </div>
        <div className="font-mono text-xs text-ink-muted tabular-nums">
          {filtered.length} workspace(s)
        </div>
      </div>

      {/* Master-Detail Explorer Layout */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="space-y-3 xl:col-span-7">
          {projectsQuery.isLoading ? (
            <Panel>
              <LoadingState label="Loading project portfolio..." />
            </Panel>
          ) : pagedProjects.length === 0 ? (
            <Panel>
              <EmptyState
                icon={FolderKanban}
                title={
                  searchQuery || statusFilter || formatFilter
                    ? "No Matching Workspaces"
                    : "No Projects Ingested"
                }
                description={
                  searchQuery || statusFilter || formatFilter
                    ? "Adjust search or lifecycle stage filters."
                    : "Create your first COBOL modernization workspace to ingest sources, analyze IR, and generate Java 21 artifacts."
                }
              />
            </Panel>
          ) : (
            <DataTable
              rows={pagedProjects}
              columns={columns}
              getRowKey={(p) => p.id}
              selectedKey={inspectedProject?.id ?? null}
              onSelectRow={(p) => {
                setInspectedId(p.id);
                setActiveProjectId(p.id);
              }}
            />
          )}

          {totalPages > 1 && (
            <div className="flex items-center justify-between text-xs text-ink-secondary">
              <span className="font-mono tabular-nums">
                Page {safePage} of {totalPages}
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  aria-label="Previous page"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rounded border border-border bg-surface p-1.5 disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  aria-label="Next page"
                  disabled={safePage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="rounded border border-border bg-surface p-1.5 disabled:opacity-40"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Sticky Contextual Project Inspector */}
        <div className="xl:col-span-5">
          {inspectedProject ? (
            <Panel
              title={`Workspace Inspector — ${inspectedProject.name}`}
              description={
                inspectedProject.description ||
                "Read-only manifest, source artifacts, verification runs, and audit trail"
              }
              actions={
                <Link
                  to={`/studio?projectId=${inspectedProject.id}`}
                  onClick={() => setActiveProjectId(inspectedProject.id)}
                  className="inline-flex h-7 items-center gap-1.5 rounded-md bg-accent px-2.5 text-[11px] font-semibold text-accent-ink hover:brightness-95"
                >
                  <TerminalSquare className="h-3 w-3" /> Studio
                </Link>
              }
            >
              <div className="space-y-4 text-xs">
                <dl className="divide-y divide-border rounded-md border border-border bg-surface-subtle px-3.5">
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-secondary">Manifest SHA-256</dt>
                    <dd className="font-mono text-ink-primary">
                      {inspectedProject.manifest_sha256
                        ? `${inspectedProject.manifest_sha256.slice(0, 14)}…`
                        : "Pending upload"}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-secondary">Versions Generated</dt>
                    <dd className="font-mono tabular-nums text-ink-primary">
                      {(migrationsQuery.data ?? []).length}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-secondary">Latest Verification</dt>
                    <dd className="font-mono text-ink-primary">
                      {verQuery.data?.runs?.[0]?.verdict ?? "NOT_VERIFIED"}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-secondary">Access Policy</dt>
                    <dd className="inline-flex items-center gap-1 font-mono text-ink-muted">
                      <Shield className="h-3 w-3 text-accent" /> Owner-Isolated
                    </dd>
                  </div>
                </dl>

                <div className="flex flex-wrap gap-2">
                  <Link
                    to={`/analysis?projectId=${inspectedProject.id}`}
                    onClick={() => setActiveProjectId(inspectedProject.id)}
                    className="rounded-md border border-border-strong bg-surface-elevated px-2.5 py-1 text-[11px] font-medium text-ink-primary hover:border-accent"
                  >
                    IR Explorer
                  </Link>
                  <Link
                    to={`/traceability?projectId=${inspectedProject.id}`}
                    className="rounded-md border border-border-strong bg-surface-elevated px-2.5 py-1 text-[11px] font-medium text-ink-primary hover:border-accent"
                  >
                    Traceability Graph
                  </Link>
                  <Link
                    to={`/evidence?projectId=${inspectedProject.id}`}
                    className="rounded-md border border-border-strong bg-surface-elevated px-2.5 py-1 text-[11px] font-medium text-ink-primary hover:border-accent"
                  >
                    Evidence &amp; Reports
                  </Link>
                </div>

                <div className="space-y-1.5">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                    Source Files ({(sourcesQuery.data ?? []).length})
                  </div>
                  <div className="max-h-36 divide-y divide-border overflow-y-auto rounded-md border border-border bg-surface-subtle">
                    {(sourcesQuery.data ?? []).map((src) => (
                      <div
                        key={src.id}
                        className="flex items-center justify-between px-3 py-1.5 font-mono text-[11px]"
                      >
                        <span className="truncate text-ink-primary">{src.relative_path}</span>
                        <StatusBadge
                          label={src.classification}
                          variant={src.classification === "COPYBOOK" ? "warning" : "info"}
                        />
                      </div>
                    ))}
                    {(sourcesQuery.data ?? []).length === 0 && (
                      <div className="p-3 text-center text-ink-muted">
                        No COBOL sources uploaded.
                      </div>
                    )}
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                    Project Audit Activity
                  </div>
                  <div className="max-h-36 divide-y divide-border overflow-y-auto rounded-md border border-border bg-surface-subtle">
                    {(auditQuery.data?.items ?? []).map((ev) => (
                      <div key={ev.event_id} className="px-3 py-1.5 font-mono text-[11px]">
                        <div className="flex items-center justify-between">
                          <span className="text-ink-primary">{ev.event_type}</span>
                          <span className="text-ink-muted tabular-nums">#{ev.sequence_number}</span>
                        </div>
                        <div className="mt-0.5 text-ink-muted">
                          {ev.actor_role ?? "SYSTEM"} &middot; {formatUtcTimestamp(ev.created_at)}
                        </div>
                      </div>
                    ))}
                    {(auditQuery.data?.items ?? []).length === 0 && (
                      <div className="p-3 text-center text-ink-muted">No project events yet.</div>
                    )}
                  </div>
                </div>
              </div>
            </Panel>
          ) : (
            <Panel title="Workspace Inspector">
              <p className="text-xs text-ink-muted">
                Select a workspace from the explorer table to inspect files, versions, and audit history.
              </p>
            </Panel>
          )}
        </div>
      </div>

      {/* Compact New Project Modal */}
      <Dialog.Root open={createOpen} onOpenChange={setCreateOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px]" />
          <Dialog.Content className="fixed left-1/2 top-24 z-50 w-[92vw] max-w-md -translate-x-1/2 rounded-lg border border-border-strong bg-surface p-5 shadow-2xl focus:outline-none">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <Dialog.Title className="text-sm font-semibold text-ink-primary">
                Create Modernization Workspace
              </Dialog.Title>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Close"
                  className="rounded p-1 text-ink-muted hover:text-ink-primary"
                >
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <form onSubmit={handleSubmit} className="mt-4 space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-ink-secondary" htmlFor="proj-name">
                  Project Name
                </label>
                <Input
                  id="proj-name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. core-payroll-cobol"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary" htmlFor="proj-desc">
                  Description (optional)
                </label>
                <Input
                  id="proj-desc"
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Payroll settlement & copybooks"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary" htmlFor="proj-fmt">
                  COBOL Source Format
                </label>
                <Select
                  id="proj-fmt"
                  value={cobolFormat}
                  onChange={(e) => setCobolFormat(e.target.value as "auto" | "fixed" | "free")}
                >
                  <option value="auto">Auto-Detect (Recommended)</option>
                  <option value="fixed">Fixed Format (Cols 1-72)</option>
                  <option value="free">Free Format</option>
                </Select>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Dialog.Close asChild>
                  <Button type="button" variant="secondary">
                    Cancel
                  </Button>
                </Dialog.Close>
                <Button
                  type="submit"
                  variant="primary"
                  loading={createMutation.isPending}
                  disabled={!name.trim() || createMutation.isPending}
                >
                  <FolderPlus className="h-3.5 w-3.5" />
                  Create Project
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
