import * as Tooltip from "@radix-ui/react-tooltip";
import { useQueryClient } from "@tanstack/react-query";
import { LogOut, PanelLeftClose, PanelLeftOpen, Shield, X } from "lucide-react";
import { useEffect } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useNotifications } from "../../hooks/useNotifications";
import { useWorkspace } from "../../hooks/useWorkspace";
import { getAuthToken } from "../../services/apiClient";
import { getCachedUser, logoutSession } from "../../services/authService";
import { BrandMark } from "../ui/BrandMark";
import { NAV_ITEMS, NAV_SECTIONS } from "./navigation";

interface SidebarProps {
  mobileOpen: boolean;
  onClose: () => void;
}

export function Sidebar({ mobileOpen, onClose }: SidebarProps) {
  const { sidebarCollapsed, toggleSidebarCollapsed, activeProjectId } = useWorkspace();
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const navigate = useNavigate();

  const hasToken = Boolean(getAuthToken());
  const cachedUser = getCachedUser();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        toggleSidebarCollapsed();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggleSidebarCollapsed]);

  const handleSignOut = async () => {
    try {
      await logoutSession();
      await queryClient.invalidateQueries();
      notify({
        title: "Signed out",
        message: "Session tokens revoked and cleared.",
        tone: "info",
      });
    } catch {
      notify({
        title: "Signed out locally",
        message: "Cleared browser session tokens.",
        tone: "info",
      });
    } finally {
      onClose();
      navigate("/profile");
    }
  };

  const renderContent = (collapsed: boolean) => (
    <div className="flex h-full flex-col border-r border-border bg-canvas">
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-border px-3">
        <NavLink
          to="/"
          onClick={onClose}
          className="flex min-w-0 items-center gap-2.5 focus-visible:outline-none"
        >
          <BrandMark size={24} />
          {!collapsed && (
            <div className="min-w-0">
              <div className="truncate font-sans text-[13px] font-semibold tracking-[0.07em] text-ink-primary">
                LEGACYX
              </div>
              <div className="truncate text-[10px] text-ink-muted">
                Modernize with evidence.
              </div>
            </div>
          )}
        </NavLink>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={toggleSidebarCollapsed}
            title={collapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded p-1 text-ink-muted transition hover:bg-surface-elevated hover:text-ink-primary lg:inline-flex"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-3.5 w-3.5" />
            ) : (
              <PanelLeftClose className="h-3.5 w-3.5" />
            )}
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="rounded p-1 text-ink-muted hover:text-ink-primary lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      <nav aria-label="Primary Navigation" className="min-h-0 flex-1 space-y-4 overflow-y-auto px-2 py-3">
        {NAV_SECTIONS.map((section) => (
          <div key={section}>
            {!collapsed && (
              <div className="mb-1 px-2.5 font-mono text-[10px] font-medium uppercase tracking-[0.09em] text-ink-muted/85">
                {section}
              </div>
            )}
            <ul className="space-y-0.5">
              {NAV_ITEMS.filter((item) => item.section === section).map((item) => {
                const Icon = item.icon;
                const toTarget =
                  activeProjectId &&
                  item.to !== "/" &&
                  item.to !== "/projects" &&
                  item.to !== "/settings" &&
                  item.to !== "/profile"
                    ? `${item.to}?projectId=${activeProjectId}`
                    : item.to;

                const link = (
                  <NavLink
                    to={toTarget}
                    end={item.to === "/"}
                    onClick={onClose}
                    className={({ isActive }) =>
                      `group relative flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[12.5px] transition ${
                        collapsed ? "justify-center px-0" : ""
                      } ${
                        isActive
                          ? "bg-surface-elevated font-medium text-ink-primary"
                          : "text-ink-secondary hover:bg-surface hover:text-ink-primary"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && !collapsed && (
                          <span
                            aria-hidden="true"
                            className="absolute bottom-1.5 left-0 top-1.5 w-[2px] rounded-full bg-accent"
                          />
                        )}
                        <Icon
                          aria-hidden="true"
                          strokeWidth={isActive ? 2 : 1.75}
                          className={`h-4 w-4 shrink-0 transition ${
                            isActive
                              ? "text-accent"
                              : "text-ink-muted group-hover:text-ink-secondary"
                          }`}
                        />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </>
                    )}
                  </NavLink>
                );

                return (
                  <li key={item.to}>
                    {collapsed ? (
                      <Tooltip.Root delayDuration={150}>
                        <Tooltip.Trigger asChild>{link}</Tooltip.Trigger>
                        <Tooltip.Portal>
                          <Tooltip.Content
                            side="right"
                            sideOffset={8}
                            className="z-50 rounded-md border border-border-strong bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-primary shadow-lg"
                          >
                            <div className="font-medium">{item.label}</div>
                            {item.description && (
                              <div className="text-[10px] text-ink-muted">{item.description}</div>
                            )}
                          </Tooltip.Content>
                        </Tooltip.Portal>
                      </Tooltip.Root>
                    ) : (
                      link
                    )}
                  </li>
                );
              })}

              {section === "SYSTEM" && (
                <li>
                  <button
                    type="button"
                    onClick={() => void handleSignOut()}
                    title={hasToken ? "Revoke active token & sign out" : "Sign in"}
                    className={`flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[12.5px] text-ink-secondary transition hover:bg-rose-500/10 hover:text-danger ${
                      collapsed ? "justify-center px-0" : ""
                    }`}
                  >
                    <LogOut aria-hidden="true" strokeWidth={1.75} className="h-4 w-4 shrink-0 text-ink-muted" />
                    {!collapsed && <span>{hasToken ? "Sign Out" : "Sign In"}</span>}
                  </button>
                </li>
              )}
            </ul>
          </div>
        ))}
      </nav>

      {!collapsed && (
        <div className="shrink-0 border-t border-border px-3 py-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.06em] text-ink-secondary">
              <Shield aria-hidden="true" className="h-3 w-3 text-accent" />
              {cachedUser ? cachedUser.role : "LOCAL SESSION"}
            </span>
            <span className="font-mono text-[10px] text-ink-muted">v0.1.0</span>
          </div>
          <div className="mt-1 truncate text-[10.5px] text-ink-muted">
            Enterprise Modernization Platform
          </div>
        </div>
      )}
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 transition-all duration-150 lg:block ${
          sidebarCollapsed ? "w-14" : "w-[228px]"
        }`}
      >
        {renderContent(sidebarCollapsed)}
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60 backdrop-blur-[1px]" onClick={onClose} />
          <aside className="relative z-10 h-full w-64 max-w-[82vw]">{renderContent(false)}</aside>
        </div>
      )}
    </>
  );
}
