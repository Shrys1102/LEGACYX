import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "../components/layout/AppShell";
import { LoadingState } from "../components/shared/LoadingState";

const DashboardPage = lazy(() =>
  import("../features/dashboard/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const ProjectsPage = lazy(() =>
  import("../features/projects/ProjectsPage").then((m) => ({ default: m.ProjectsPage })),
);
const MigrationStudioPage = lazy(() =>
  import("../features/studio/MigrationStudioPage").then((m) => ({ default: m.MigrationStudioPage })),
);
const AnalysisPage = lazy(() =>
  import("../features/analysis/AnalysisPage").then((m) => ({ default: m.AnalysisPage })),
);
const DependenciesPage = lazy(() =>
  import("../features/dependencies/DependenciesPage").then((m) => ({ default: m.DependenciesPage })),
);
const RulesPage = lazy(() =>
  import("../features/rules/RulesPage").then((m) => ({ default: m.RulesPage })),
);
const MigrationPage = lazy(() =>
  import("../features/migration/MigrationPage").then((m) => ({ default: m.MigrationPage })),
);
const VerificationPage = lazy(() =>
  import("../features/verification/VerificationPage").then((m) => ({ default: m.VerificationPage })),
);
const FailureAnalysisPage = lazy(() =>
  import("../features/failures/FailureAnalysisPage").then((m) => ({ default: m.FailureAnalysisPage })),
);
const SelfHealingPage = lazy(() =>
  import("../features/repairs/SelfHealingPage").then((m) => ({ default: m.SelfHealingPage })),
);
const TraceabilityPage = lazy(() =>
  import("../features/traceability/TraceabilityPage").then((m) => ({ default: m.TraceabilityPage })),
);
const AuditPage = lazy(() =>
  import("../features/audit/AuditPage").then((m) => ({ default: m.AuditPage })),
);
const EvidenceReportsPage = lazy(() =>
  import("../features/evidence/EvidenceReportsPage").then((m) => ({ default: m.EvidenceReportsPage })),
);
const SettingsPage = lazy(() =>
  import("../features/settings/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const ProfilePage = lazy(() =>
  import("../features/profile/ProfilePage").then((m) => ({ default: m.ProfilePage })),
);

export function AppRoutes() {
  return (
    <AppShell>
      <Suspense fallback={<LoadingState label="Initializing engineering workstation..." />}>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/studio" element={<MigrationStudioPage />} />
          <Route path="/analysis" element={<AnalysisPage />} />
          <Route path="/dependencies" element={<DependenciesPage />} />
          <Route path="/rules" element={<RulesPage />} />
          <Route path="/migration" element={<MigrationPage />} />
          <Route path="/verification" element={<VerificationPage />} />
          <Route path="/failures" element={<FailureAnalysisPage />} />
          <Route path="/repairs" element={<SelfHealingPage />} />
          <Route path="/traceability" element={<TraceabilityPage />} />
          <Route path="/audit" element={<AuditPage />} />
          <Route path="/evidence" element={<EvidenceReportsPage />} />
          <Route path="/deployment" element={<EvidenceReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </AppShell>
  );
}
