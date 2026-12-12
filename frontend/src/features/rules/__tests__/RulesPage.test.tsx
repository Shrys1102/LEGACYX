import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "../../../hooks/useNotifications";
import { createQueryClient } from "../../../app/App";
import { AppRoutes } from "../../../app/router";

describe("Business Rules Workspace", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders extracted rules, deterministic evidence, AI interpretation, and review controls", async () => {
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
                source_type: "upload",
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
      if (url.includes("/rules/extraction-runs")) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }));
      }
      if (url.includes("/rules/55555555-5555-5555-5555-555555555555/source")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              rule_id: "55555555-5555-5555-5555-555555555555",
              rule_code: "RULE-PAYROLLTAX-0001",
              program_id: "PAYROLLTAX",
              source_references: [{ file: "PAYROLLTAX.cbl", start_line: 11, end_line: 11, start_column: 11, end_column: 44, source_text: "COMPUTE WS-TAX = WS-SALARY * 0.18" }],
              evidence: [],
              source_snippets: [
                {
                  file: "PAYROLLTAX.cbl",
                  file_id: "f1",
                  start_line: 11,
                  end_line: 11,
                  context_start_line: 10,
                  lines: [{ line_number: 11, text: "           COMPUTE WS-TAX = WS-SALARY * 0.18" }],
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/rules")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              project_id: "11111111-1111-1111-1111-111111111111",
              total: 1,
              limit: 100,
              offset: 0,
              items: [
                {
                  schema_version: "1.0.0",
                  rule_id: "55555555-5555-5555-5555-555555555555",
                  rule_code: "RULE-PAYROLLTAX-0001",
                  rule_fingerprint: "fp1",
                  project_id: "11111111-1111-1111-1111-111111111111",
                  program_id: "PAYROLLTAX",
                  rule_name: "WS-TAX Multiplication",
                  rule_category: "FINANCIAL",
                  natural_language_description: "COMPUTE updates WS-TAX using WS-SALARY * 0.18.",
                  formal_expression: {
                    raw_expression: "WS-SALARY * 0.18",
                    operation_type: "MULTIPLICATION",
                    normalized_expression: "WS-TAX = WS-SALARY * 0.18",
                    identifiers: ["WS-SALARY", "WS-TAX"],
                    literals: ["0.18"],
                  },
                  input_variables: [
                    { name: "WS-SALARY", role: "INPUT", data_type: "NUMERIC_DECIMAL", pic_raw: "9(07)V99", digits: 9, scale: 2, signed: false, declared: true, declaration_span: null },
                  ],
                  output_variables: [
                    { name: "WS-TAX", role: "OUTPUT", data_type: "NUMERIC_DECIMAL", pic_raw: "9(07)V99", digits: 9, scale: 2, signed: false, declared: true, declaration_span: null },
                  ],
                  conditions: [],
                  branches: [],
                  dependencies: ["PARA:1000-CALC-PAYROLL"],
                  source_references: [{ file: "PAYROLLTAX.cbl", start_line: 11, end_line: 11, start_column: 11, end_column: 44, source_text: "COMPUTE WS-TAX = WS-SALARY * 0.18" }],
                  evidence: [
                    {
                      evidence_id: "EVD-1",
                      ir_node_id: "STMT-00001",
                      paragraph_name: "1000-CALC-PAYROLL",
                      verb: "COMPUTE",
                      original_statement: "COMPUTE WS-TAX = WS-SALARY * 0.18",
                      source_span: { file: "PAYROLLTAX.cbl", start_line: 11, end_line: 11, start_column: 11, end_column: 44, source_text: null },
                      source_file_sha256: "abc",
                    },
                  ],
                  extraction_method: "DETERMINISTIC_IR",
                  confidence: 1.0,
                  confidence_rationale: "Deterministic AST/IR extraction.",
                  validation_status: "EXTRACTED",
                  ambiguity_notes: [],
                  ai_interpretation: null,
                  review_comment: null,
                  created_at: "2026-12-03T00:00:00Z",
                  updated_at: "2026-12-03T00:00:00Z",
                },
              ],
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
          <MemoryRouter initialEntries={["/rules"]}>
            <AppRoutes />
          </MemoryRouter>
        </NotificationProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByText("RULE-PAYROLLTAX-0001")).toBeInTheDocument();
    expect(await screen.findByText("WS-TAX = WS-SALARY * 0.18")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Validate Rule/i })).toBeInTheDocument();
  });
});
