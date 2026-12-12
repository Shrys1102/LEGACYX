import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "../../../hooks/useNotifications";
import { createQueryClient } from "../../../app/App";
import { AppRoutes } from "../../../app/router";

describe("Migration Workspace", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders distinct Generated, Validated, Compiled, Verified, and Approval states", async () => {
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
                name: "m4-demo",
                description: null,
                source_type: "upload",
                cobol_format: "auto",
                status: "MIGRATED_PENDING_APPROVAL",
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
      if (url.endsWith("/migrations")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                migration_id: "77777777-7777-7777-7777-777777777777",
                project_id: "11111111-1111-1111-1111-111111111111",
                version_number: 1,
                version_tag: "v1",
                lifecycle_state: "VALIDATED",
                validation_status: "PASSED",
                compilation_status: "TOOLING_UNAVAILABLE",
                verification_status: "NOT_VERIFIED_M5_PENDING",
                approval_status: "PENDING_APPROVAL",
                reviewer: null,
                review_comment: null,
                reviewed_at: null,
                artifacts_count: 1,
                created_at: "2026-12-03T00:00:00Z",
                updated_at: "2026-12-03T00:00:00Z",
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/migrations/77777777-7777-7777-7777-777777777777")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              migration_id: "77777777-7777-7777-7777-777777777777",
              project_id: "11111111-1111-1111-1111-111111111111",
              version_number: 1,
              version_tag: "v1",
              lifecycle_state: "VALIDATED",
              validation_status: "PASSED",
              compilation_status: "TOOLING_UNAVAILABLE",
              verification_status: "NOT_VERIFIED_M5_PENDING",
              approval_status: "PENDING_APPROVAL",
              reviewer: null,
              review_comment: null,
              reviewed_at: null,
              artifacts_count: 1,
              output_dir: "./generated/1111/v1",
              validation: { is_valid: true, checks_run: ["java_delimiter_balance"], diagnostics: [] },
              compilation: {
                status: "TOOLING_UNAVAILABLE",
                executed_in_sandbox: false,
                docker_image: "legacyx-java-runner:latest",
                exit_code: null,
                detail: "Docker Engine not available.",
                diagnostics: [],
              },
              report: {
                report_version: "1.0.0",
                migration_id: "77777777-7777-7777-7777-777777777777",
                project_id: "11111111-1111-1111-1111-111111111111",
                version_tag: "v1",
                generated_at: "2026-12-03T00:00:00Z",
                lifecycle_state: "VALIDATED",
                validation_status: "PASSED",
                compilation_status: "TOOLING_UNAVAILABLE",
                verification_status: "NOT_VERIFIED_M5_PENDING",
                approval_status: "PENDING_APPROVAL",
                planning_mode: "DETERMINISTIC",
                units_count: 1,
                generated_files_count: 1,
                traceability_entries_count: 1,
                unsupported_constructs_count: 0,
                unsupported_constructs: [],
                warnings: [],
                dependency_blockers: [],
              },
              created_at: "2026-12-03T00:00:00Z",
              updated_at: "2026-12-03T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/artifacts")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              migration_id: "77777777-7777-7777-7777-777777777777",
              total: 1,
              items: [
                {
                  id: "88888888-8888-8888-8888-888888888888",
                  relative_path: "src/main/java/com/legacyx/migrated/pay/PayService.java",
                  artifact_type: "JAVA_SERVICE",
                  sha256: "abc",
                  line_count: 2,
                  compile_status: "TOOLING_UNAVAILABLE",
                  approval_status: "PENDING_APPROVAL",
                  created_at: "2026-12-03T00:00:00Z",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/artifacts/88888888")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "88888888-8888-8888-8888-888888888888",
              relative_path: "src/main/java/com/legacyx/migrated/pay/PayService.java",
              artifact_type: "JAVA_SERVICE",
              sha256: "abc",
              line_count: 2,
              compile_status: "TOOLING_UNAVAILABLE",
              approval_status: "PENDING_APPROVAL",
              created_at: "2026-12-03T00:00:00Z",
              content: "package com.legacyx.migrated.pay;\npublic class PayService {}",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/source")) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }));
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });

    const queryClient = createQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <NotificationProvider>
          <MemoryRouter initialEntries={["/migration"]}>
            <AppRoutes />
          </MemoryRouter>
        </NotificationProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("GENERATED: v1")).toBeInTheDocument();
    expect(screen.getByText("VALIDATION: PASSED")).toBeInTheDocument();
    expect(screen.getByText("COMPILE: TOOLING_UNAVAILABLE")).toBeInTheDocument();
    expect(screen.getByText("VERIFIED: NOT_VERIFIED_M5_PENDING")).toBeInTheDocument();
    expect(screen.getByText("APPROVAL: PENDING_APPROVAL")).toBeInTheDocument();
    expect(await screen.findByText(/public class PayService/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Approve Migration/i })).toBeInTheDocument();
  });
});
