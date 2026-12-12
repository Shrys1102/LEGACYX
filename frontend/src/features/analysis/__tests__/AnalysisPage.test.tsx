import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "../../../hooks/useNotifications";
import { createQueryClient } from "../../../app/App";
import { AppRoutes } from "../../../app/router";

describe("Code Analysis Workspace", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders COBOL file explorer, code viewer, and analysis report tabs from API", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "ok",
              service: "LEGACYX",
              version: "0.1.0",
              environment: "test",
              timestamp: "2026-12-03T00:00:00Z",
              database: { status: "connected", configured: true, detail: "ok" },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/system/info")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              service: "LEGACYX",
              version: "0.1.0",
              environment: "test",
              database: { status: "connected", configured: true, detail: "ok" },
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
              llm: { provider: "none", configured: false, model: null },
              capabilities: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/api/v1/projects")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "11111111-1111-1111-1111-111111111111",
                name: "payroll-demo",
                description: null,
                source_type: "zip",
                cobol_format: "auto",
                status: "ANALYZED",
                manifest_sha256: "abc",
                files_count: 1,
                programs_count: 1,
                copybooks_count: 0,
                created_at: "2026-12-03T00:00:00Z",
                updated_at: "2026-12-03T00:00:00Z",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/source")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "22222222-2222-2222-2222-222222222222",
                project_id: "11111111-1111-1111-1111-111111111111",
                relative_path: "PAYCALC.cbl",
                classification: "PROGRAM",
                is_probable_main: true,
                source_format: "FIXED",
                encoding: "utf-8",
                size_bytes: 120,
                line_count: 3,
                code_lines: 3,
                comment_lines: 0,
                blank_lines: 0,
                sha256: "deadbeef12345678",
                is_duplicate_content: false,
                duplicate_of_path: null,
                created_at: "2026-12-03T00:00:00Z",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/source/22222222")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "22222222-2222-2222-2222-222222222222",
              project_id: "11111111-1111-1111-1111-111111111111",
              relative_path: "PAYCALC.cbl",
              classification: "PROGRAM",
              source_format: "FIXED",
              encoding: "utf-8",
              sha256: "deadbeef12345678",
              line_count: 2,
              content: "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PAYCALC.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/analysis")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              project_id: "11111111-1111-1111-1111-111111111111",
              analysis_id: "33333333-3333-3333-3333-333333333333",
              job_id: "44444444-4444-4444-4444-444444444444",
              status: "COMPLETED",
              parser_name: "cobol-py-antlr4",
              parser_version: "0.2.1",
              ir_version: "1.0.0",
              supportability_tier: "AUTO_MIGRATABLE",
              created_at: "2026-12-03T00:00:00Z",
              report: {
                ir_version: "1.0.0",
                overview: {
                  files_analyzed: 1,
                  programs_identified: 1,
                  copybooks_identified: 0,
                  total_lines: 2,
                  code_lines: 2,
                  comment_lines: 0,
                  blank_lines: 0,
                  parser_diagnostics_count: 0,
                  error_count: 0,
                  warning_count: 0,
                },
                programs: [],
                operation_inventory: {
                  assignments: 1,
                  arithmetic_ops: 1,
                  conditionals: 0,
                  loops: 0,
                  paragraph_invocations: 0,
                  program_calls: 0,
                  io_operations: 1,
                  string_operations: 0,
                  unsupported_constructs: 0,
                  partial_constructs: 0,
                },
                compatibility: {
                  overall_tier: "AUTO_MIGRATABLE",
                  supported_constructs: ["COMPUTE", "DISPLAY"],
                  partially_supported_constructs: [],
                  unsupported_constructs: [],
                  migration_risks: [],
                },
                fact_vs_inference: {
                  confirmed_facts: ["Parsed 1 COBOL program(s)."],
                  inferred_findings: ["Heuristic probable main: PAYCALC.cbl."],
                },
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    const queryClient = createQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <NotificationProvider>
          <MemoryRouter initialEntries={["/analysis"]}>
            <AppRoutes />
          </MemoryRouter>
        </NotificationProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("PAYCALC.cbl")).toBeInTheDocument();
    expect(await screen.findByText(/PROGRAM-ID\. PAYCALC\./)).toBeInTheDocument();
    expect(await screen.findByText("AUTO_MIGRATABLE")).toBeInTheDocument();
    expect(screen.getByText("Business Operation Inventory")).toBeInTheDocument();
  });
});
