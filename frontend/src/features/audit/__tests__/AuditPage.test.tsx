import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createQueryClient } from "../../../app/App";
import { NotificationProvider } from "../../../hooks/useNotifications";
import { clearAuthSession } from "../../../services/apiClient";
import { AuditPage } from "../AuditPage";

function renderAuditPage() {
  const queryClient = createQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <NotificationProvider>
        <MemoryRouter initialEntries={["/audit"]}>
          <AuditPage />
        </MemoryRouter>
      </NotificationProvider>
    </QueryClientProvider>,
  );
}

describe("M8 Enterprise Audit & Governance Page", () => {
  const origCreateObjectURL = URL.createObjectURL;
  const origRevokeObjectURL = URL.revokeObjectURL;

  afterEach(() => {
    URL.createObjectURL = origCreateObjectURL;
    URL.revokeObjectURL = origRevokeObjectURL;
    clearAuthSession();
    vi.restoreAllMocks();
  });

  it("renders 15-link traceability, hash-chain verification, audit timeline, and triggers export + login", async () => {
    const projectId = "11111111-1111-1111-1111-111111111111";
    const migrationId = "22222222-2222-2222-2222-222222222222";

    URL.createObjectURL = vi.fn(() => "blob:mock-zip-url");
    URL.revokeObjectURL = vi.fn();
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);

      if (url.includes("/api/v1/auth/login")) {
        return new Response(
          JSON.stringify({
            access_token: "jwt-test-token",
            refresh_token: "refresh-test-token",
            token_type: "bearer",
            expires_at: "2026-12-03T20:00:00Z",
            user: {
              id: "33333333-3333-3333-3333-333333333333",
              email: "auditor@legacyx.local",
              full_name: "Enterprise Auditor",
              role: "AUDITOR",
              is_active: true,
              last_login_at: "2026-12-03T18:00:00Z",
              created_at: "2026-12-03T17:00:00Z",
            },
            permissions: ["audit:read", "audit:verify", "evidence:export"],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes("/api/v1/auth/me")) {
        return new Response(
          JSON.stringify({
            authenticated: true,
            auth_enforced: true,
            user_id: "33333333-3333-3333-3333-333333333333",
            email: "auditor@legacyx.local",
            full_name: "Enterprise Auditor",
            role: "AUDITOR",
            permissions: ["audit:read", "audit:verify", "evidence:export"],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.endsWith("/api/v1/projects")) {
        return new Response(
          JSON.stringify([
            {
              id: projectId,
              name: "Payroll Ledger M8",
              description: "Payroll modernization",
              cobol_format: "fixed",
              status: "ANALYZED",
              created_at: "2026-12-03T17:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes(`/api/v1/projects/${projectId}/migrations`)) {
        return new Response(
          JSON.stringify([
            {
              migration_id: migrationId,
              project_id: projectId,
              version_number: 1,
              version_tag: "v1.0.0",
              lifecycle_state: "APPROVED",
              compilation_status: "COMPILED",
              validation_status: "PASSED",
              created_at: "2026-12-03T17:30:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes("/api/v1/audit/verify")) {
        return new Response(
          JSON.stringify({
            valid: true,
            status: "VERIFIED",
            total_events: 4,
            verified_events: 4,
            project_events_count: 4,
            tampered_event_ids: [],
            broken_link_event_ids: [],
            missing_sequence_numbers: [],
            latest_event_hash: "a".repeat(64),
            trust_boundary_note:
              "Hash-chain integrity proves sequential consistency within database storage unless externally anchored.",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes(`/api/v1/projects/${projectId}/traceability`)) {
        return new Response(
          JSON.stringify({
            project_id: projectId,
            project_name: "Payroll Ledger M8",
            migration_id: migrationId,
            version_tag: "v1.0.0",
            lifecycle_states: ["GENERATED", "VALIDATED", "COMPILED", "VERIFIED", "APPROVED"],
            completeness: {
              total_cobol_statements: 10,
              mapped_cobol_statements: 10,
              cobol_coverage_pct: 100.0,
              total_business_rules: 2,
              rules_with_java_mapping: 2,
              rules_with_test_coverage: 2,
              rule_coverage_pct: 100.0,
              total_generated_artifacts: 3,
              unmapped_java_artifacts: [],
              source_elements_without_target: [],
              unsupported_constructs: [],
            },
            links: [
              {
                trace_id: "trace-1",
                mapping_precision: "EXACT",
                source_file: "PAYCALC.cbl",
                source_sha256: "b".repeat(64),
                source_line_range: "40-62",
                ast_ir_node_id: "CALC-PAY",
                program_id: "PAYCALC",
                migration_ir_element: "calculatePay",
                business_rules: [{ rule_id: "r1", rule_code: "BR-PAY-001" }],
                generated_file: "src/main/java/com/legacyx/migrated/PaycalcService.java",
                target_class: "PaycalcService",
                target_method: "calculatePay",
                java_line_range: "22-48",
                target_sha256: "c".repeat(64),
                transformation_method: "DETERMINISTIC",
                validation_status: "VALIDATED",
                dependency_adapters: [],
                test_cases: [{ test_id: "t1", name: "regular_hours" }],
                cobol_execution_summary: { exit_code: 0 },
                java_execution_summary: { exit_code: 0 },
                comparison_summary: { verdict: "EQUIVALENT" },
                failure_diagnoses: [],
                repair_history: [
                  {
                    repair_id: "44444444-4444-4444-4444-444444444444",
                    status: "APPLIED",
                    proposed_by_actor_id: "eng-1",
                    approvals: [
                      {
                        decision: "APPROVED",
                        reviewer: "rev@legacyx.local",
                        comment: "Verified ROUNDED scale",
                      },
                    ],
                  },
                ],
                migration_version: { version_tag: "v1.0.0" },
                regression_results: [],
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes("/api/v1/audit/events")) {
        return new Response(
          JSON.stringify({
            total: 1,
            items: [
              {
                event_id: "55555555-5555-5555-5555-555555555555",
                sequence_number: 4,
                project_id: projectId,
                actor_id: "33333333-3333-3333-3333-333333333333",
                actor_role: "REVIEWER",
                migration_id: migrationId,
                version_tag: "v1.0.0",
                event_type: "REPAIR_APPROVED",
                entity_type: "repair_proposal",
                entity_id: "44444444-4444-4444-4444-444444444444",
                outcome: "SUCCESS",
                correlation_id: "corr-1234",
                artifact_hashes: {},
                payload: {},
                previous_event_hash: "0".repeat(64),
                event_hash: "a".repeat(64),
                created_at: "2026-12-03T17:45:00Z",
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes(`/api/v1/projects/${projectId}/evidence/export`)) {
        return new Response(new Blob(["PK-zip-mock"], { type: "application/zip" }), {
          status: 200,
          headers: { "Content-Disposition": 'attachment; filename="payroll-evidence.zip"' },
        });
      }

      return new Response(JSON.stringify({}), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    renderAuditPage();

    expect(screen.getByRole("heading", { name: "Audit Reports" })).toBeInTheDocument();
    expect(await screen.findByText("CHAIN: VERIFIED")).toBeInTheDocument();
    expect(await screen.findByText("PAYCALC.cbl:40-62")).toBeInTheDocument();
    expect(screen.getAllByText("EXACT").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("VERIFIED").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("APPROVED").length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("button", { name: /Audit Timeline/i }));
    expect(await screen.findByText("REPAIR_APPROVED")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Repairs & Approvals/i }));
    expect(await screen.findByText(/rev@legacyx.local/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Export ZIP Bundle/i }));
    await waitFor(() => {
      expect(clickSpy).toHaveBeenCalled();
    });

    fireEvent.click(screen.getByRole("button", { name: /Switch Account/i }));
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "auditor@legacyx.local" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword!123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Authenticate" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/auth/login"),
        expect.objectContaining({ method: "POST" }),
      );
    });
  });
});
