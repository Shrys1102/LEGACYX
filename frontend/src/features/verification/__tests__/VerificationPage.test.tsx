import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "../../../hooks/useNotifications";
import { VerificationPage } from "../VerificationPage";

const mockGetPreflight = vi.fn();
const mockListProjects = vi.fn();
const mockListMigrations = vi.fn();
const mockListVerifications = vi.fn();
const mockGetDetail = vi.fn();
const mockListTests = vi.fn();
const mockListComparisons = vi.fn();
const mockListFailures = vi.fn();

vi.mock("../../../services/verificationService", () => ({
  getVerificationPreflight: () => mockGetPreflight(),
  triggerVerification: vi.fn(),
  listMigrationVerifications: (id: string) => mockListVerifications(id),
  getVerificationDetail: (id: string) => mockGetDetail(id),
  listVerificationTests: (id: string, f: unknown) => mockListTests(id, f),
  listVerificationComparisons: (id: string) => mockListComparisons(id),
  listVerificationFailures: (id: string) => mockListFailures(id),
  rerunVerification: vi.fn(),
  getVerificationReport: vi.fn(),
}));

vi.mock("../../../services/analysisService", () => ({
  listProjects: () => mockListProjects(),
}));

vi.mock("../../../services/migrationService", () => ({
  listProjectMigrations: (id: string) => mockListMigrations(id),
}));

describe("Verification Center", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockGetPreflight.mockResolvedValue({
      overall_status: "TOOLING_UNAVAILABLE",
      host_execution_blocked: true,
      sandbox_ready: false,
      os_platform: "Windows",
      missing_tools: ["docker", "cobc", "java", "mvn"],
      install_instructions: {},
    });
    mockListProjects.mockResolvedValue([{ id: "p1", name: "payroll-m5" }]);
    mockListMigrations.mockResolvedValue([
      {
        migration_id: "m1",
        project_id: "p1",
        version_number: 1,
        version_tag: "v1",
        lifecycle_state: "VALIDATED",
      },
    ]);
    mockListVerifications.mockResolvedValue({
      migration_id: "m1",
      runs: [
        {
          verification_id: "ver-1",
          project_id: "p1",
          migration_id: "m1",
          version_number: 1,
          run_status: "VERIFICATION_COMPLETED",
          verdict: "FAILED_EQUIVALENCE",
          claim_scope: "NOT_EQUIVALENT",
          total_cases: 4,
          cases_executed: 4,
          passed_cases: 3,
          failed_cases: 1,
          inconclusive_cases: 0,
          match_percentage: 75.0,
          business_rule_coverage_pct: 80.0,
        },
      ],
      latest_report: null,
    });
    mockGetDetail.mockResolvedValue({
      verification_id: "ver-1",
      project_id: "p1",
      migration_id: "m1",
      version_number: 1,
      run_status: "VERIFICATION_COMPLETED",
      verdict: "FAILED_EQUIVALENCE",
      claim_scope: "NOT_EQUIVALENT",
      total_cases: 4,
      cases_executed: 4,
      passed_cases: 3,
      failed_cases: 1,
      inconclusive_cases: 0,
      match_percentage: 75.0,
      business_rule_coverage_pct: 80.0,
      preflight: {
        overall_status: "TOOLING_UNAVAILABLE",
        sandbox_ready: false,
        missing_tools: ["docker"],
      },
      normalization_policy: {},
      report: {
        report_version: "1.0.0",
        verification_id: "ver-1",
        project_id: "p1",
        migration_id: "m1",
        version_tag: "v1",
        generated_at: new Date().toISOString(),
        run_status: "VERIFICATION_COMPLETED",
        verdict: "FAILED_EQUIVALENCE",
        claim_scope: "NOT_EQUIVALENT",
        claim_rationale: "1 mismatch detected on rounding boundary.",
        source_hashes: {},
        generated_artifact_hashes: {},
        compiler_versions: { cobol: "gnucobol 3.1", java: "OpenJDK 21" },
        runtime_versions: {},
        test_suite_id: "ts-1",
        total_cases: 4,
        cases_executed: 4,
        eligible_completed_comparisons: 4,
        passed_cases: 3,
        failed_cases: 1,
        inconclusive_cases: 0,
        compilation_failures: 0,
        execution_failures: 0,
        match_percentage: 75.0,
        business_rule_coverage_pct: 80.0,
        covered_rule_ids: ["RULE-1"],
        uncovered_rule_ids: ["RULE-2"],
        untested_areas: ["Rule RULE-2 uncovered"],
        decimal_comparisons_total: 4,
        decimal_comparisons_passed: 3,
        traceability_links: [],
      },
    });
    mockListComparisons.mockResolvedValue({
      verification_id: "ver-1",
      total: 1,
      items: [
        {
          id: "c1",
          test_code: "TC-0001",
          program_id: "PAYCALC",
          outcome: "NOT_EQUIVALENT",
          inconclusive_reason: null,
          mismatch_categories: ["DECIMAL_ROUNDING_MISMATCH"],
          comparisons: [
            {
              comparison_type: "KEY_VALUE_NUMERIC",
              field_or_channel: "GROSS-PAY",
              cobol_value: "100.00",
              java_value: "100.01",
              comparison_policy: "EXACT_SCALE",
              expected_result: "100.00 (scale=2)",
              actual_result: "100.01 (scale=2)",
              difference: "diff=0.01",
              passed: false,
            },
          ],
          cobol_captured: { raw_stdout: "GROSS-PAY=100.00", exit_code: 0 },
          java_captured: { raw_stdout: "GROSS-PAY=100.01", exit_code: 0 },
          summary: "Detected 1 mismatch.",
        },
      ],
    });
    mockListTests.mockResolvedValue({
      verification_id: "ver-1",
      total: 1,
      items: [
        {
          id: "t1",
          test_code: "TC-0001",
          program_id: "PAYCALC",
          title: "Decimal midpoint precision check",
          category: "DECIMAL_PRECISION",
          generation_method: "DETERMINISTIC_IR",
          is_intentionally_invalid: false,
          expected_error_or_overflow: false,
          input_values: { "EMP-HOURS-WORKED": "40.55" },
          stdin_lines: [],
          related_rule_ids: ["RULE-1"],
          source_references: ["PAYCALC.cbl:11"],
          execution_status: "NOT_EQUIVALENT",
        },
      ],
    });
    mockListFailures.mockResolvedValue({
      verification_id: "ver-1",
      total: 1,
      items: [
        {
          test_code: "TC-0001",
          program_id: "PAYCALC",
          likely_category: "DECIMAL_ROUNDING_MISMATCH",
          confidence: 0.9,
          root_cause_hypothesis: "HALF_UP vs truncation mismatch.",
          evidence_summary: "GROSS-PAY: COBOL=100.00 vs Java=100.01",
          is_hypothesis: true,
          auto_applied: false,
          generation_mode: "DETERMINISTIC_HEURISTIC",
          cobol_source_refs: ["PAYCALC.cbl:11"],
          java_traceability_refs: [],
          related_rule_ids: ["RULE-1"],
          suggested_review_action: "Verify ROUNDED clause.",
        },
      ],
    });
  });

  it("renders preflight alert, side-by-side comparison diff, test explorer, AI hypothesis, and report", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <NotificationProvider>
          <MemoryRouter>
            <VerificationPage />
          </MemoryRouter>
        </NotificationProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Sandbox Tooling Unavailable/)).toBeInTheDocument();
      expect(screen.getByText("FAILED_EQUIVALENCE")).toBeInTheDocument();
      expect(screen.getByText(/GROSS-PAY=100.01/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/Test Explorer/));
    await waitFor(() => {
      expect(screen.getByText(/Decimal midpoint precision check/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/AI Diagnosis/));
    await waitFor(() => {
      expect(screen.getByText(/HALF_UP vs truncation mismatch/)).toBeInTheDocument();
      expect(screen.getByText("HYPOTHESIS ONLY")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/Report & Evidence/));
    await waitFor(() => {
      expect(screen.getByText(/Download Report JSON/)).toBeInTheDocument();
    });
  });
});
