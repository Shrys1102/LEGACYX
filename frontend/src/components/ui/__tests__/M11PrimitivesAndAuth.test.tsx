import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { DependencyFlowGraph } from "../../../features/dependencies/components/DependencyFlowGraph";
import { WorkspaceProvider } from "../../../hooks/useWorkspace";
import {
  apiGet,
  clearAuthSession,
  getAuthToken,
  getRefreshToken,
  setAuthTokens,
} from "../../../services/apiClient";
import type { AdapterExecutionOutput, DependencyInventoryItem } from "../../../types/dependency";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "../accordion";
import { Alert, AlertDescription, AlertTitle } from "../alert";
import { Badge } from "../badge";
import { Button } from "../Button";
import { ConfirmDialog } from "../ConfirmDialog";
import { DataTable, type DataColumn } from "../DataTable";
import { Drawer } from "../Drawer";
import { DropdownMenu } from "../DropdownMenu";
import { LifecycleStateStrip } from "../LifecycleStateStrip";
import { Progress } from "../progress";
import { Tabs } from "../Tabs";

describe("M11 Design System Primitives, Auth Rotation & Dependency Graph", () => {
  beforeAll(() => {
    if (typeof globalThis.ResizeObserver === "undefined") {
      globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
    }
  });

  afterEach(() => {
    vi.restoreAllMocks();
    clearAuthSession();
  });

  it("renders accessible Button, Tabs, DataTable, and LifecycleStateStrip states", () => {
    const onTab = vi.fn();
    const onSelectRow = vi.fn();
    interface Row {
      id: string;
      name: string;
    }
    const rows: Row[] = [
      { id: "r1", name: "PAYCALC" },
      { id: "r2", name: "BILLING" },
    ];
    const cols: DataColumn<Row>[] = [{ key: "name", header: "Workspace", render: (r) => r.name }];

    render(
      <div>
        <Button variant="primary" loading>
          Running
        </Button>
        <Tabs
          items={[
            { key: "overview", label: "Overview", count: 2 },
            { key: "detail", label: "Detail" },
          ]}
          value="overview"
          onChange={onTab}
        />
        <DataTable rows={rows} columns={cols} getRowKey={(r) => r.id} selectedKey="r1" onSelectRow={onSelectRow} />
        <LifecycleStateStrip activeStates={["GENERATED", "REQUIRES_REVIEW"]} />
      </div>,
    );

    const btn = screen.getByRole("button", { name: "Running" });
    expect(btn).toBeDisabled();
    expect(btn.className).toContain("text-accent-ink");

    const detailTab = screen.getByRole("tab", { name: "Detail" });
    fireEvent.click(detailTab);
    expect(onTab).toHaveBeenCalledWith("detail");

    fireEvent.click(screen.getByText("BILLING"));
    expect(onSelectRow).toHaveBeenCalledWith({ id: "r2", name: "BILLING" });

    expect(screen.getByText("REQUIRES_REVIEW")).toBeInTheDocument();
  });

  it("performs single-flight 401 refresh token rotation and replays concurrent calls", async () => {
    setAuthTokens("expired-access", "valid-refresh-1");

    let protectedCalls = 0;
    let refreshCalls = 0;
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/refresh")) {
        refreshCalls += 1;
        return new Response(
          JSON.stringify({
            access_token: "fresh-access-2",
            refresh_token: "fresh-refresh-2",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      protectedCalls += 1;
      const authHeader = (init?.headers as Record<string, string>)?.Authorization ?? "";
      if (authHeader === "Bearer fresh-access-2") {
        return new Response(JSON.stringify({ ok: true, call: protectedCalls }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ detail: "Token expired" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    });

    const [resA, resB] = await Promise.all([
      apiGet<{ ok: boolean }>("/api/v1/projects"),
      apiGet<{ ok: boolean }>("/api/v1/system/info"),
    ]);

    expect(resA.ok).toBe(true);
    expect(resB.ok).toBe(true);
    expect(refreshCalls).toBe(1);
    expect(getAuthToken()).toBe("fresh-access-2");
    expect(getRefreshToken()).toBe("fresh-refresh-2");
    expect(fetchSpy).toHaveBeenCalled();
  });

  it("maps DependencyFlowGraph Column 2 Java Adapters by both dependency UUID and dependency_code", async () => {
    const inventories: DependencyInventoryItem[] = [
      {
        id: "uuid-dep-1",
        dependency_code: "DEP-FILE-001",
        name: "PAYFILE",
        category: "FILE_IO",
        related_program: "PAYCALC",
        migration_feasibility: "AUTOMATICALLY_MIGRATED",
        modernization_group: "AUTOMATICALLY_MIGRATED",
        risk_level: "LOW",
        human_review_status: "ACCEPTED",
        review_comment: null,
        details: {},
      },
      {
        id: "uuid-dep-2",
        dependency_code: "DEP-SQL-001",
        name: "EXEC SQL",
        category: "SQL_DB",
        related_program: "PAYCALC",
        migration_feasibility: "REQUIRES_HUMAN_REVIEW",
        modernization_group: "REQUIRES_HUMAN_REVIEW",
        risk_level: "MEDIUM",
        human_review_status: "PENDING",
        review_comment: null,
        details: {},
      },
    ];

    const adapterRuns: AdapterExecutionOutput[] = [
      {
        adapter_name: "CobolFileAdapter",
        dependency_id: "DEP-FILE-001", // matches item.dependency_code
        dependency_name: "PAYFILE",
        category: "FILE_IO",
        capabilities: [],
        compatible: true,
        feasibility: "AUTOMATICALLY_MIGRATED",
        migration_plan_steps: [],
        generated_artifacts: [],
        validation_requirements: [],
        warnings: [],
        requires_human_review: false,
      },
      {
        adapter_name: "JdbcPayrollAdapter",
        dependency_id: "uuid-dep-2", // matches item.id
        dependency_name: "EXEC SQL",
        category: "SQL_DB",
        capabilities: [],
        compatible: true,
        feasibility: "REQUIRES_HUMAN_REVIEW",
        migration_plan_steps: [],
        generated_artifacts: [],
        validation_requirements: [],
        warnings: [],
        requires_human_review: true,
      },
    ];

    const onSelect = vi.fn();
    render(
      <WorkspaceProvider>
        <DependencyFlowGraph
          inventories={inventories}
          adapterRuns={adapterRuns}
          selectedItemId="uuid-dep-1"
          onSelectItem={onSelect}
        />
      </WorkspaceProvider>,
    );

    await waitFor(() => {
      expect(screen.getByLabelText("Dependency Topology Graph")).toBeInTheDocument();
    });
    expect(screen.getByText(/1 program\(s\).*2 dependency node\(s\).*2 adapter run\(s\)/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /PAYCALC.*EXEC SQL/ }));
    expect(onSelect).toHaveBeenCalledWith("uuid-dep-2");
  });

  it("renders LEGACYX-themed shadcn ConfirmDialog, Drawer, Badge, Alert, Progress, Accordion, and DropdownMenu", () => {
    const onConfirm = vi.fn();
    const onMenu = vi.fn();
    const { rerender } = render(
      <div>
        <Badge variant="accent">SHADCN_INTEGRATED</Badge>
        <Alert variant="warning">
          <AlertTitle>Sandbox Disabled</AlertTitle>
          <AlertDescription>Docker runtime unavailable.</AlertDescription>
        </Alert>
        <Progress value={75} aria-label="Coverage progress" />
        <Accordion type="single" collapsible defaultValue="s1">
          <AccordionItem value="s1">
            <AccordionTrigger>Stage 1 Details</AccordionTrigger>
            <AccordionContent>Verified source digest</AccordionContent>
          </AccordionItem>
        </Accordion>
        <DropdownMenu
          triggerLabel="Export Actions"
          options={[{ id: "json", label: "Download JSON", onSelect: onMenu }]}
        />
      </div>,
    );

    expect(screen.getByText("SHADCN_INTEGRATED")).toBeInTheDocument();
    expect(screen.getByText("Sandbox Disabled")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Coverage progress" })).toBeInTheDocument();
    expect(screen.getByText("Verified source digest")).toBeInTheDocument();

    rerender(
      <Drawer open={true} onOpenChange={() => {}} title="Inspector Drawer">
        <div>Drawer Body</div>
      </Drawer>,
    );
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Inspector Drawer")).toBeInTheDocument();

    rerender(
      <ConfirmDialog
        open={true}
        onOpenChange={() => {}}
        title="Confirm Action"
        description="Verify destructive confirmation."
        confirmLabel="Proceed"
        confirmVariant="danger"
        onConfirm={onConfirm}
      />,
    );
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Proceed" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});
