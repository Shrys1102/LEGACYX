import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createQueryClient } from "../../../app/App";
import { NotificationProvider } from "../../../hooks/useNotifications";
import { WorkspaceProvider } from "../../../hooks/useWorkspace";
import { DashboardPage } from "../../dashboard/DashboardPage";
import { FailureAnalysisPage } from "../../failures/FailureAnalysisPage";
import { ProfilePage } from "../../profile/ProfilePage";
import { TraceabilityPage } from "../../traceability/TraceabilityPage";
import { MigrationStudioPage } from "../MigrationStudioPage";

function wrap(ui: JSX.Element) {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <NotificationProvider>
        <WorkspaceProvider>
          <MemoryRouter>{ui}</MemoryRouter>
        </WorkspaceProvider>
      </NotificationProvider>
    </QueryClientProvider>,
  );
}

const PROJECT_ID = "11111111-1111-1111-1111-111111111111";
const MIGRATION_ID = "22222222-2222-2222-2222-222222222222";
const VER_ID = "33333333-3333-3333-3333-333333333333";

function installEnterpriseFetchMock() {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);

    if (url.endsWith("/api/v1/health")) {
      return new Response(
        JSON.stringify({
          status: "ok",
          service: "LEGACYX",
          version: "0.1.0",
          environment: "production",
          timestamp: "2026-12-03T18:00:00Z",
          database: { status: "connected", configured: true, detail: "Connected" },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.endsWith("/api/v1/system/info")) {
      return new Response(
        JSON.stringify({
          service: "LEGACYX",
          version: "0.1.0",
          environment: "production",
          database: { status: "connected", configured: true, detail: "Connected" },
          storage: { upload_dir: "/app/uploads", generated_dir: "/app/generated", max_upload_size_mb: 50, max_archive_files: 500, host_execution_disabled: true },
          tooling: { gnucobol_available: false, gnucobol_path: null, java_available: false, java_path: null, maven_available: false, maven_path: null, docker_available: true, docker_path: "docker", docker_daemon_running: true, verification_tooling_available: true },
          llm: { provider: "openai", configured: true, model: "gpt-4.1" },
          capabilities: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.endsWith("/api/v1/projects")) {
      return new Response(
        JSON.stringify([
          {
            id: PROJECT_ID,
            name: "Core Payroll COBOL",
            description: "Payroll calculation module",
            source_type: "upload",
            cobol_format: "fixed",
            status: "ANALYZED",
            manifest_sha256: "a".repeat(64),
            files_count: 2,
            programs_count: 1,
            copybooks_count: 1,
            created_at: "2026-12-03T17:00:00Z",
            updated_at: "2026-12-03T17:30:00Z",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.endsWith(`/api/v1/projects/${PROJECT_ID}/source`)) {
      return new Response(
        JSON.stringify([
          {
            id: "src-1",
            project_id: PROJECT_ID,
            relative_path: "PAYCALC.cbl",
            classification: "PROGRAM",
            is_probable_main: true,
            source_format: "FIXED",
            encoding: "utf-8",
            size_bytes: 500,
            line_count: 20,
            code_lines: 18,
            comment_lines: 2,
            blank_lines: 0,
            sha256: "b".repeat(64),
            is_duplicate_content: false,
            duplicate_of_path: null,
            created_at: "2026-12-03T17:05:00Z",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.endsWith(`/api/v1/projects/${PROJECT_ID}/source/src-1`)) {
      return new Response(
        JSON.stringify({
          id: "src-1",
          project_id: PROJECT_ID,
          relative_path: "PAYCALC.cbl",
          classification: "PROGRAM",
          source_format: "FIXED",
          encoding: "utf-8",
          sha256: "b".repeat(64),
          line_count: 3,
          content: "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PAYCALC.\n           COMPUTE WS-PAY ROUNDED = WS-H * WS-R.",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.includes(`/api/v1/projects/${PROJECT_ID}/rules`)) {
      return new Response(
        JSON.stringify({
          total: 1,
          items: [
            {
              rule_id: "r1",
              rule_code: "BR-PAY-001",
              rule_name: "Overtime multiplier 1.50",
              rule_category: "ARITHMETIC",
              validation_status: "EXTRACTED",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.endsWith(`/api/v1/projects/${PROJECT_ID}/migrations`)) {
      return new Response(
        JSON.stringify([
          {
            migration_id: MIGRATION_ID,
            project_id: PROJECT_ID,
            version_number: 1,
            version_tag: "v1.0.0",
            lifecycle_state: "COMPILED",
            validation_status: "PASSED",
            compilation_status: "COMPILED",
            verification_status: "FAILED_EQUIVALENCE",
            approval_status: "PENDING_REVIEW",
            artifacts_count: 1,
            created_at: "2026-12-03T17:20:00Z",
            updated_at: "2026-12-03T17:20:00Z",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.endsWith(`/api/v1/migrations/${MIGRATION_ID}/verification`)) {
      return new Response(
        JSON.stringify({
          migration_id: MIGRATION_ID,
          runs: [
            {
              verification_id: VER_ID,
              project_id: PROJECT_ID,
              migration_id: MIGRATION_ID,
              version_number: 1,
              run_status: "VERIFICATION_COMPLETED",
              verdict: "FAILED_EQUIVALENCE",
              claim_scope: "SANDBOX_EXECUTED",
              total_cases: 10,
              cases_executed: 10,
              passed_cases: 9,
              failed_cases: 1,
              inconclusive_cases: 0,
              match_percentage: 90,
              business_rule_coverage_pct: 100,
              created_at: "2026-12-03T17:25:00Z",
              updated_at: "2026-12-03T17:25:00Z",
            },
          ],
          latest_report: null,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.endsWith(`/api/v1/verifications/${VER_ID}/diagnoses`)) {
      return new Response(
        JSON.stringify([
          {
            diagnosis_id: "diag-1",
            verification_run_id: VER_ID,
            test_code: "TC-0008",
            program_id: "PAYCALC",
            failure_category: "ROUNDING_MISMATCH",
            diagnosis_status: "DIAGNOSIS_COMPLETE",
            confidence: 0.94,
            root_cause_hypothesis: "Rounding mode truncated instead of ROUNDED HALF_UP.",
            evidence_summary: "607.03 vs 607.02",
            is_hypothesis: true,
            generation_mode: "HYBRID_AI_RCA",
            cobol_source_refs: ["PAYCALC.cbl:15"],
            related_rule_ids: ["BR-PAY-001"],
            original_output: "GROSS=607.03",
            generated_output: "GROSS=607.02",
            analysis: {
              ir_node_ids: ["CALC-OVERTIME"],
            },
            rca: {
              suspected_root_cause: "Rounding boolean set to false instead of true.",
              proposed_correction: "Pass true to CobolDecimal.assign rounding flag.",
              risk_level: "LOW",
              confidence_methodology: "Deterministic diff + scale evidence",
              required_regression_tests: ["TC-0008"],
              is_confirmed: false,
              target_file_hint: "PaycalcService.java",
            },
            created_at: "2026-12-03T17:26:00Z",
          },
        ]),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.includes(`/api/v1/projects/${PROJECT_ID}/traceability`)) {
      return new Response(
        JSON.stringify({
          project_id: PROJECT_ID,
          project_name: "Core Payroll COBOL",
          migration_id: MIGRATION_ID,
          version_tag: "v1.0.0",
          lifecycle_states: ["GENERATED", "VALIDATED", "COMPILED"],
          completeness: {
            total_cobol_statements: 5,
            mapped_cobol_statements: 5,
            cobol_coverage_pct: 100.0,
            total_business_rules: 1,
            rules_with_java_mapping: 1,
            rules_with_test_coverage: 1,
            rule_coverage_pct: 100.0,
            total_generated_artifacts: 2,
            unmapped_java_artifacts: [],
            source_elements_without_target: [],
            unsupported_constructs: [],
          },
          links: [
            {
              trace_id: "t1",
              mapping_precision: "EXACT",
              source_file: "PAYCALC.cbl",
              source_sha256: "b".repeat(64),
              source_line_range: "PAYCALC.cbl:12-18",
              ast_ir_node_id: "CALC-PAY",
              program_id: "PAYCALC",
              migration_ir_element: "PAYCALC::CALC-PAY",
              business_rules: [{ rule_code: "BR-PAY-001", validation_status: "VALIDATED" }],
              generated_file: "PaycalcService.java",
              target_class: "PaycalcService",
              target_method: "calculate",
              java_line_range: "PaycalcService.java:20-45",
              target_sha256: "c".repeat(64),
              transformation_method: "DETERMINISTIC",
              validation_status: "VALIDATED",
              dependency_adapters: [],
              test_cases: [{ test_code: "TC-0008" }],
              cobol_execution_summary: { completed: 1 },
              java_execution_summary: { completed: 1 },
              comparison_summary: { equivalent: 0, not_equivalent: 1 },
              failure_diagnoses: [{ diagnosis_id: "diag-1" }],
              repair_history: [],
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
              event_id: "ev-1",
              sequence_number: 1,
              project_id: PROJECT_ID,
              actor_id: "u1",
              actor_role: "ENGINEER",
              migration_id: MIGRATION_ID,
              version_tag: "v1.0.0",
              event_type: "MIGRATION_GENERATED",
              entity_type: "migration_run",
              entity_id: MIGRATION_ID,
              outcome: "SUCCESS",
              correlation_id: "corr-1",
              artifact_hashes: {},
              payload: {},
              previous_event_hash: "0".repeat(64),
              event_hash: "d".repeat(64),
              created_at: "2026-12-03T17:20:00Z",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.includes("/api/v1/auth/me")) {
      return new Response(
        JSON.stringify({
          authenticated: true,
          auth_enforced: true,
          user_id: "u1",
          email: "lead.architect@legacyx.local",
          full_name: "Lead Architect",
          role: "REVIEWER",
          permissions: ["project:read", "repair:approve", "evidence:export"],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    if (url.includes(`/api/v1/migrations/${MIGRATION_ID}/artifacts`)) {
      return new Response(
        JSON.stringify({ migration_id: MIGRATION_ID, total: 0, items: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }

    return new Response(JSON.stringify([]), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
}

describe("LEGACYX Enterprise Reconstructed Workspaces", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Command Center Overview from live API telemetry", async () => {
    installEnterpriseFetchMock();
    wrap(<DashboardPage />);

    expect(screen.getByRole("heading", { name: "Platform Overview" })).toBeInTheDocument();
    expect(await screen.findByText(/Modernization Pipeline — Core Payroll COBOL/)).toBeInTheDocument();
    expect(await screen.findByText("9/10 Pass")).toBeInTheDocument();
    expect(await screen.findByText("MIGRATION_GENERATED")).toBeInTheDocument();
  });

  it("renders Migration Studio 3-pane workspace with COBOL source code viewer", async () => {
    installEnterpriseFetchMock();
    wrap(<MigrationStudioPage />);

    expect(screen.getByRole("heading", { name: "Migration Studio" })).toBeInTheDocument();
    expect(await screen.findByText("PAYCALC.cbl")).toBeInTheDocument();
    expect(await screen.findByText(/PROGRAM-ID/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Rules & Deps" }));
    expect(await screen.findByText("BR-PAY-001")).toBeInTheDocument();
  });

  it("renders Failure Analysis clearly labeling unconfirmed hypothesis vs regression proof", async () => {
    installEnterpriseFetchMock();
    wrap(<FailureAnalysisPage />);

    expect(await screen.findByText(/UNCONFIRMED AI\/RCA HYPOTHESIS/i)).toBeInTheDocument();
    expect(screen.getByText("GROSS=607.03")).toBeInTheDocument();
    expect(screen.getByText("GROSS=607.02")).toBeInTheDocument();
  });

  it("renders Traceability Center 15-link provenance inspector", async () => {
    installEnterpriseFetchMock();
    wrap(<TraceabilityPage />);

    expect((await screen.findAllByText(/PAYCALC.cbl:12-18/)).length).toBeGreaterThanOrEqual(1);
    expect(await screen.findByText(/15-Link Chain Relationship Inspector/)).toBeInTheDocument();
  });

  it("renders User Profile RBAC permissions cleanly", async () => {
    installEnterpriseFetchMock();
    wrap(<ProfilePage />);

    expect(await screen.findByText("REVIEWER: lead.architect@legacyx.local")).toBeInTheDocument();
    expect(screen.getByText("repair:approve")).toBeInTheDocument();
  });
});
