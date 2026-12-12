import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  Container,
  Menu,
  Moon,
  RefreshCw,
  Search,
  Sun,
  UserCircle2,
  X,
} from "lucide-react";
import { useState, useEffect } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useNotifications } from "../../hooks/useNotifications";
import { useHealthQuery, useSystemInfoQuery } from "../../hooks/useSystemStatus";
import { useWorkspace } from "../../hooks/useWorkspace";
import { listProjects } from "../../services/analysisService";
import { fetchAuditEvents } from "../../services/auditService";
import { getCachedUser } from "../../services/authService";
import { formatUtcTimestamp } from "../../utils/format";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  CommandShortcut,
} from "../ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "../ui/popover";
import { ScrollArea } from "../ui/scroll-area";
import { StatusBadge } from "../ui/StatusBadge";
import { Tooltip } from "../ui/Tooltip";
import { Breadcrumbs } from "./Breadcrumbs";
import { NAV_ITEMS } from "./navigation";

interface TopBarProps {
  onOpenMobileMenu: () => void;
}

export function TopBar({ onOpenMobileMenu }: TopBarProps) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const { notify } = useNotifications();
  const { data: health, isError, isFetching } = useHealthQuery();
  const { data: sysInfo } = useSystemInfoQuery();
  const {
    activeProjectId,
    setActiveProjectId,
    theme,
    toggleTheme,
    toggleSidebarCollapsed,
    commandOpen,
    setCommandOpen,
  } = useWorkspace();

  const [activityOpen, setActivityOpen] = useState(false);

  const urlProjectId = searchParams.get("projectId") ?? searchParams.get("project_id") ?? "";
  useEffect(() => {
    if (urlProjectId && urlProjectId !== activeProjectId) {
      setActiveProjectId(urlProjectId);
    }
  }, [urlProjectId, activeProjectId, setActiveProjectId]);

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
    enabled:
      health?.database?.status === "connected" ||
      Boolean(urlProjectId) ||
      Boolean(activeProjectId),
    retry: false,
  });

  const projects = Array.isArray(projectsQuery.data) ? projectsQuery.data : [];

  useEffect(() => {
    if (!activeProjectId && projects.length > 0) {
      setActiveProjectId(projects[0].id);
    }
  }, [activeProjectId, projects, setActiveProjectId]);

  const recentActivityQuery = useQuery({
    queryKey: ["audit", "events", "topbar", activeProjectId],
    queryFn: () =>
      fetchAuditEvents({
        project_id: activeProjectId || undefined,
        limit: 8,
      }),
    enabled: activityOpen,
    retry: false,
  });

  const handleProjectSelect = (nextId: string) => {
    setActiveProjectId(nextId);
    const nextParams = new URLSearchParams(searchParams);
    if (nextId) nextParams.set("projectId", nextId);
    else nextParams.delete("projectId");
    setSearchParams(nextParams, { replace: true });
  };

  const handleRefresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["system"] });
    await queryClient.invalidateQueries({ queryKey: ["projects"] });
    notify({
      title: "Telemetry synchronized",
      message: "Backend health, Docker runner readiness, and workspaces refreshed.",
      tone: "info",
    });
  };

  let apiBadge: { label: string; variant: "success" | "warning" | "danger" | "neutral" } = {
    label: "API: CHECKING",
    variant: "neutral",
  };
  if (isError) {
    apiBadge = { label: "API: UNREACHABLE", variant: "danger" };
  } else if (health) {
    apiBadge =
      health.status === "ok"
        ? { label: "API: ONLINE", variant: "success" }
        : { label: "API: DEGRADED", variant: "warning" };
  }

  let dbBadge: { label: string; variant: "success" | "warning" | "danger" | "neutral" } = {
    label: "PG: UNKNOWN",
    variant: "neutral",
  };
  if (health) {
    if (health.database.status === "connected") {
      dbBadge = { label: "PG: CONNECTED", variant: "success" };
    } else if (health.database.status === "not_configured") {
      dbBadge = { label: "PG: UNCONFIGURED", variant: "warning" };
    } else {
      dbBadge = { label: "PG: UNREACHABLE", variant: "danger" };
    }
  }

  const sandboxReady = sysInfo?.tooling?.verification_tooling_available;

  const cachedUser = getCachedUser();
  const auditActivity = Array.isArray(recentActivityQuery.data?.items)
    ? recentActivityQuery.data.items
    : [];

  const actions = [
    {
      id: "theme",
      label: theme === "dark" ? "Switch to Porcelain Light Theme" : "Switch to Graphite Dark Theme",
      detail: "Appearance",
      run: () => toggleTheme(),
    },
    {
      id: "sidebar",
      label: "Toggle Navigation Sidebar",
      detail: "⌘B",
      run: () => toggleSidebarCollapsed(),
    },
    {
      id: "refresh",
      label: "Synchronize Backend & Docker Telemetry",
      detail: "Sync",
      run: () => void handleRefresh(),
    },
  ];

  return (
    <>
      <header className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-border bg-canvas/95 px-3 backdrop-blur sm:px-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation"
            className="shrink-0 rounded-md border border-border p-1.5 text-ink-secondary hover:text-ink-primary lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>
          <Breadcrumbs />
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          {projects.length > 0 && (
            <select
              aria-label="Active workspace project"
              value={activeProjectId}
              onChange={(e) => handleProjectSelect(e.target.value)}
              className="hidden h-7 max-w-[180px] truncate rounded-md border border-border bg-surface px-2 text-xs font-medium text-ink-primary focus:border-accent focus:outline-none md:block"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={() => setCommandOpen(true)}
            aria-label="Global workspace search"
            className="inline-flex h-7 items-center gap-2 rounded-md border border-border bg-surface px-2 text-xs text-ink-muted transition hover:border-border-strong hover:text-ink-primary"
          >
            <Search className="h-3.5 w-3.5 shrink-0" />
            <span className="hidden sm:inline">Search</span>
            <kbd className="hidden rounded bg-surface-elevated px-1.5 py-0.5 font-mono text-[10px] text-ink-muted sm:inline">
              ⌘K
            </kbd>
          </button>

          <Popover open={activityOpen} onOpenChange={setActivityOpen}>
            <PopoverTrigger asChild>
              <button
                type="button"
                aria-label="Recent audit activity"
                className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-border bg-surface text-ink-secondary transition hover:border-border-strong hover:text-ink-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                title="Backend Audit Activity"
              >
                <Bell className="h-3.5 w-3.5" />
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-80">
              <div className="flex items-center justify-between border-b border-border pb-2">
                <span className="text-xs font-semibold text-ink-primary">
                  Recent Audit Activity
                </span>
                <button
                  type="button"
                  aria-label="Close audit activity"
                  onClick={() => setActivityOpen(false)}
                  className="rounded p-0.5 text-ink-muted hover:text-ink-primary"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <ScrollArea className="mt-2 h-64 pr-2">
                <div className="space-y-1.5 text-[11px]">
                  {recentActivityQuery.isLoading ? (
                    <div className="py-4 text-center text-ink-muted">Loading ledger events...</div>
                  ) : auditActivity.length === 0 ? (
                    <div className="py-4 text-center text-ink-muted">
                      No audit events recorded yet.
                    </div>
                  ) : (
                    auditActivity.map((ev) => (
                      <div
                        key={ev.event_id}
                        className="rounded border border-border/70 bg-surface-subtle px-2.5 py-1.5"
                      >
                        <div className="flex items-center justify-between font-mono">
                          <span className="font-medium text-ink-primary">{ev.event_type}</span>
                          <span className="text-ink-muted tabular-nums">#{ev.sequence_number}</span>
                        </div>
                        <div className="mt-0.5 text-ink-muted">
                          {ev.actor_role ?? "SYSTEM"} &middot; {formatUtcTimestamp(ev.created_at)}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </ScrollArea>
              <div className="mt-2 border-t border-border pt-2 text-right">
                <Link
                  to="/audit"
                  onClick={() => setActivityOpen(false)}
                  className="text-[11px] font-medium text-accent hover:underline"
                >
                  Open Forensic Audit Ledger &rarr;
                </Link>
              </div>
            </PopoverContent>
          </Popover>

          <Tooltip content={theme === "dark" ? "Switch to Porcelain Light" : "Switch to Graphite Dark"}>
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to porcelain light theme" : "Switch to graphite dark theme"}
              className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-border bg-surface text-ink-secondary transition hover:border-border-strong hover:text-ink-primary"
            >
              {theme === "dark" ? (
                <Sun className="h-3.5 w-3.5" />
              ) : (
                <Moon className="h-3.5 w-3.5" />
              )}
            </button>
          </Tooltip>

          <Link
            to="/profile"
            className="hidden h-7 items-center gap-1.5 rounded-md border border-border bg-surface px-2 font-mono text-[11px] text-ink-secondary transition hover:border-border-strong hover:text-ink-primary md:inline-flex"
            title="RBAC Identity & Session"
          >
            <UserCircle2 className="h-3.5 w-3.5 text-accent" />
            <span className="whitespace-nowrap">{cachedUser ? cachedUser.role : "SESSION"}</span>
          </Link>

          <div className="flex shrink-0 items-center gap-1.5">
            <StatusBadge label={apiBadge.label} variant={apiBadge.variant} dot />
            <div className="hidden sm:block">
              <StatusBadge label={dbBadge.label} variant={dbBadge.variant} dot />
            </div>
            {sysInfo && (
              <div className="hidden xl:block">
                <StatusBadge
                  icon={Container}
                  label={sandboxReady ? "SANDBOX: READY" : "SANDBOX: OFFLINE"}
                  variant={sandboxReady ? "accent" : "warning"}
                />
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => void handleRefresh()}
            disabled={isFetching}
            aria-label="Refresh backend telemetry"
            title="Refresh backend telemetry"
            className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-border bg-surface text-ink-secondary transition hover:border-border-strong hover:text-ink-primary disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? "animate-spin" : ""}`} />
          </button>
        </div>
      </header>

      <CommandDialog open={commandOpen} onOpenChange={setCommandOpen}>
        <CommandInput placeholder="Jump to workspace, project, or engineering command..." />
        <CommandList>
          <CommandEmpty>No matching workspaces, projects, or commands.</CommandEmpty>
          {projects.length > 0 && (
            <>
              <CommandGroup heading={`Projects (${projects.length})`}>
                {projects.slice(0, 6).map((p) => (
                  <CommandItem
                    key={p.id}
                    value={`${p.name} ${p.id} ${p.status}`}
                    onSelect={() => {
                      setActiveProjectId(p.id);
                      setCommandOpen(false);
                      navigate(
                        `${location.pathname === "/" ? "/studio" : location.pathname}?projectId=${p.id}`,
                      );
                    }}
                  >
                    <span className="font-medium text-ink-primary">{p.name}</span>
                    <CommandShortcut>{p.status}</CommandShortcut>
                  </CommandItem>
                ))}
              </CommandGroup>
              <CommandSeparator />
            </>
          )}

          <CommandGroup heading="Workspace Actions">
            {actions.map((act) => (
              <CommandItem
                key={act.id}
                value={`${act.label} ${act.detail}`}
                onSelect={() => {
                  act.run();
                  setCommandOpen(false);
                }}
              >
                <span className="font-medium text-ink-primary">{act.label}</span>
                <CommandShortcut className="text-accent">{act.detail}</CommandShortcut>
              </CommandItem>
            ))}
          </CommandGroup>

          <CommandSeparator />

          <CommandGroup heading="Workspaces">
            {NAV_ITEMS.map((route) => {
              const Icon = route.icon;
              return (
                <CommandItem
                  key={route.to}
                  value={`${route.label} ${route.description ?? ""} ${route.section}`}
                  onSelect={() => {
                    setCommandOpen(false);
                    const suffix =
                      activeProjectId &&
                      route.to !== "/" &&
                      route.to !== "/settings" &&
                      route.to !== "/profile"
                        ? `?projectId=${activeProjectId}`
                        : "";
                    navigate(`${route.to}${suffix}`);
                  }}
                >
                  <Icon className="h-4 w-4 shrink-0 text-ink-muted" />
                  <div className="min-w-0 flex-1">
                    <div className="font-medium text-ink-primary">{route.label}</div>
                    <div className="truncate text-[11px] text-ink-muted">{route.description}</div>
                  </div>
                  <CommandShortcut>{route.section}</CommandShortcut>
                </CommandItem>
              );
            })}
          </CommandGroup>
        </CommandList>
      </CommandDialog>
    </>
  );
}
