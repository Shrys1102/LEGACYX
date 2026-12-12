import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "../../../hooks/useNotifications";
import { DependenciesPage } from "../../dependencies/DependenciesPage";
import { SelfHealingPage } from "../SelfHealingPage";

const mockListProjects = vi.fn();
const mockListMigrations = vi.fn();
const mockListVerifications = vi.fn();
const mockListDiagnoses = vi.fn();
const mockListRepairs = vi.fn();
const mockListDeps = vi.fn();

vi.mock("../../../services/analysisService", () => ({
  listProjects: () => mockListProjects(),
}));

vi.mock("../../../services/migrationService", () => ({
  listProjectMigrations: (id: string) => mockListMigrations(id),
}));

vi.mock("../../../services/verificationService", () => ({
  listMigrationVerifications: (id: string) => mockListVerifications(id),
}));

vi.mock("../../../services/repairService", () => ({
  diagnoseVerificationFailures: vi.fn(),
  listVerificationDiagnoses: (id: string) => mockListDiagnoses(id),
  proposeFixForDiagnosis: vi.fn(),
  listMigrationRepairs: (id: string) => mockListRepairs(id),
  approveRepair: vi.fn(),
  rejectRepair: vi.fn(),
  applyRepair: vi.fn(),
  validateRepair: vi.fn(),
  rollbackRepair: vi.fn(),
}));

vi.mock("../../../services/dependencyService", () => ({
  modernizeProjectDependencies: vi.fn(),
  listProjectDependencyModernizations: (id: string) => mockListDeps(id),
  reviewDependencyItem: vi.fn(),
}));

describe("M6 Self-Healing & Dependency Modernization Workspaces", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockListProjects.mockResolvedValue([{ id: "p1", name: "paym6" }]);
    mockListMigrations.mockResolvedValue([
      { migration_id: "m1", project_id: "p1", version_number: 1, version_tag: "v1", lifecycle_state: "VALIDATED" },
    ]);
    mockListVerifications.mockResolvedValue({
      migration_id: "m1",
      runs: [{ verification_id: "ver-1", version_number: 1, verdict: "FAILED_EQUIVALENCE" }],
    });
    mockListDiagnoses.mockResolvedValue([
      {
        diagnosis_id: "d1",
        verification_run_id: "ver-1",
        test_code: "TC-0001",
        program_id: "PAYM6",
        failure_category: "ROUNDING_MISMATCH",
        diagnosis_status: "DIAGNOSIS_COMPLETE",
        confidence: 0.92,
        root_cause_hypothesis: "CobolDecimal rounding flag mismatch.",
        evidence_summary: "100.00 vs 100.01",
        is_hypothesis: true,
        generation_mode: "DETERMINISTIC_RCA",
        cobol_source_refs: ["PAYM6.cbl:10"],
        related_rule_ids: [],
        original_output: "100.00",
        generated_output: "100.01",
        analysis: null,
        rca: { proposed_correction: "Switch rounding flag from false to true." },
        created_at: new Date().toISOString(),
      },
    ]);
    mockListRepairs.mockResolvedValue([
      {
        repair_id: "rep-1",
        project_id: "p1",
        migration_run_id: "m1",
        verification_run_id: "ver-1",
        diagnosis_id: "d1",
        attempt_number: 1,
        max_attempts: 3,
        status: "PATCH_PROPOSED",
        target_relative_path: "src/main/java/Paym6Service.java",
        risk_level: "LOW",
        summary: "Switch rounding flag",
        patches: [
          {
            patch_id: "pt-1",
            patch_version: 1,
            target_relative_path: "src/main/java/Paym6Service.java",
            original_sha256: "abcdef123456",
            patched_sha256: "654321fedcba",
            unified_diff: "--- a/Paym6Service.java\n+++ b/Paym6Service.java\n@@ -1 +1 @@\n-false\n+true",
            patch_applicable: true,
            static_validation_passed: true,
            static_validation_errors: [],
          },
        ],
        approvals: [],
        executions: [],
        regressions: [],
      },
    ]);
    mockListDeps.mockResolvedValue([
      {
        plan_id: "dp-1",
        project_id: "p1",
        version_number: 1,
        total_dependencies: 2,
        inventories: [
          {
            id: "inv-1",
            dependency_code: "DEP-0001",
            name: "PAYREC.cpy",
            category: "COPYBOOK",
            related_program: "PAYM6",
            migration_feasibility: "AUTOMATED",
            modernization_group: "AUTOMATICALLY_MIGRATED",
            risk_level: "LOW",
            human_review_status: "AUTO_ACCEPTED",
          },
        ],
        adapter_runs: [],
        generated_artifacts: [
          {
            relative_path: "src/main/java/com/legacyx/migrated/dependencies/copybooks/PayrecRecord.java",
            adapter_name: "CopybookAdapter",
            artifact_kind: "COPYBOOK_MODEL",
            sha256: "abc",
            content: "public class PayrecRecord {}",
          },
        ],
        report: {
          automatically_migrated: [{}],
          partially_migrated: [],
          requires_human_review: [],
          unsupported: [],
          not_applicable: [],
          claim_note: "Discovery & adapter stub generation only.",
        },
      },
    ]);
  });

  it("renders SelfHealingPage diagnosis, unified diff, and approval controls", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <NotificationProvider>
          <MemoryRouter>
            <SelfHealingPage />
          </MemoryRouter>
        </NotificationProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/ROUNDING_MISMATCH/)).toBeInTheDocument();
      expect(screen.getByText(/Approve Patch/)).toBeInTheDocument();
      expect(screen.getByText(/--- a\/Paym6Service\.java/)).toBeInTheDocument();
    });
  });

  it("renders DependenciesPage buckets and generated Java adapter preview", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <NotificationProvider>
          <MemoryRouter>
            <DependenciesPage />
          </MemoryRouter>
        </NotificationProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("PAYREC.cpy")).toBeInTheDocument();
      expect(screen.getByText(/public class PayrecRecord/)).toBeInTheDocument();
    });
  });
});
