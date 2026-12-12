import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "../../hooks/useNotifications";
import { WorkspaceProvider } from "../../hooks/useWorkspace";
import { createQueryClient } from "../App";
import { AppRoutes } from "../router";

function renderAtRoute(initialEntry: string) {
  const queryClient = createQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <NotificationProvider>
        <WorkspaceProvider>
          <MemoryRouter initialEntries={[initialEntry]}>
            <AppRoutes />
          </MemoryRouter>
        </WorkspaceProvider>
      </NotificationProvider>
    </QueryClientProvider>,
  );
}

describe("LEGACYX Application Shell & Routing", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders persistent sidebar, breadcrumbs, and dashboard overview", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "ok",
          service: "LEGACYX",
          version: "0.1.0",
          environment: "test",
          timestamp: "2026-12-02T17:30:00Z",
          database: {
            status: "not_configured",
            configured: false,
            detail: "DATABASE_URL is not set.",
          },
          storage: {
            upload_dir: "./uploads",
            generated_dir: "./generated",
            max_upload_size_mb: 50,
            max_archive_files: 500,
            host_execution_disabled: true,
          },
          tooling: {
            gnucobol_available: false,
            gnucobol_path: null,
            java_available: false,
            java_path: null,
            maven_available: false,
            maven_path: null,
            docker_available: false,
            docker_path: null,
          },
          llm: {
            provider: "none",
            configured: false,
            model: null,
          },
          capabilities: [
            {
              key: "api_control_plane",
              name: "FastAPI Control Plane & Health Monitoring",
              implemented: true,
              status: "operational",
              detail: "Active.",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    renderAtRoute("/");

    expect(screen.getAllByText("LEGACYX").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("link", { name: "LEGACYX" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Platform Overview" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Primary Navigation" })).toBeInTheDocument();
    expect(await screen.findByText("API: ONLINE")).toBeInTheDocument();
    expect(screen.getByText("PG: UNCONFIGURED")).toBeInTheDocument();
  });

  it.each([
    ["/projects", "Projects"],
    ["/studio", "Migration Studio"],
    ["/analysis", "Code Analysis"],
    ["/dependencies", "Dependency Modernization Center"],
    ["/rules", "Business Rules"],
    ["/migration", "Migration Workspace"],
    ["/verification", "Verification Center"],
    ["/failures", "Failure Analysis & AI RCA Hypotheses"],
    ["/repairs", "AI Self-Healing Studio"],
    ["/traceability", "Traceability Center"],
    ["/evidence", "Evidence & Reports"],
    ["/deployment", "Evidence & Reports"],
    ["/audit", "Audit Reports"],
    ["/settings", "Settings & Environment"],
    ["/profile", "User Profile & RBAC Identity"],
  ])("routes %s to %s page", async (path, heading) => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("offline"));
    renderAtRoute(path);
    expect(
      await screen.findByRole("heading", { name: heading }, { timeout: 5000 }),
    ).toBeInTheDocument();
  });
});
