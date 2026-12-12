# LEGACYX — Complete API & Frontend Integration Audit

**Audit Date**: 2026-12-04  
**Scope**: All **`69` HTTP operations** across **`64` unique API paths** extracted from FastAPI router inspection (`scratch/api_audit_full.json`) and cross-referenced against `frontend/src/services/*.ts` and UI components.

---

## 1. Integration Coverage Summary

| Category | Count | Details |
| :--- | :--- | :--- |
| **Total Backend HTTP Operations** | `69` (`64` unique URL paths) | FastAPI `/api/v1/*` router surface |
| **Fully Wired (`Endpoint -> Service -> UI`)** | **`60` (`87.0%`)** | Exercised in Chrome/UI features |
| **No Frontend Service Wrapper (`Service = NONE`)** | **`7` (`10.1%`)** | `health/live`, `health/ready`, **`auth/refresh`** (defect), `projects/{id}`, `migrations/{id}/report`, `diagnoses/{id}`, `repairs/{id}` |
| **Service Wrapper Only (`UI = NONE`)** | **`2` (`2.9%`)** | `rulesService.ts::getBusinessRule`, `verificationService.ts::getVerificationReport` |

> **Important Auth Note**: Every backend endpoint column labeled `Public / Dev-gated` reflects OpenAPI metadata; when `AUTH_ENABLED=true`, only `/health*`, `/system/info`, `/auth/login`, `/auth/refresh`, and first-time `/auth/dev-bootstrap` remain accessible without a Bearer token, while domain mutations and reads enforce JWT + RBAC + project ownership (`backend/app/auth/rbac.py`).

---

## 2. Full 69-Operation Integration Matrix

| # | Method | API Endpoint | Backend Handler | Auth Mode | Frontend Service Wrapper | Frontend UI Consumer(s) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 01 | `GET` | `/api/v1/health` | `app.api.v1.endpoints.health.health_check` | Public / Dev-gated | `systemService.ts::fetchHealth` | `useSystemStatus.ts` | **WIRED** |
| 02 | `GET` | `/api/v1/health/live` | `app.api.v1.endpoints.health.liveness_check` | Public / Dev-gated | `NONE` | `NONE` | **INFRA_ONLY** |
| 03 | `GET` | `/api/v1/health/ready` | `app.api.v1.endpoints.health.readiness_check` | Public / Dev-gated | `NONE` | `NONE` | **INFRA_ONLY** (has P1 preflight bug) |
| 04 | `GET` | `/api/v1/system/info` | `app.api.v1.endpoints.system.system_info` | Public / Dev-gated | `systemService.ts::fetchSystemInfo` | `useSystemStatus.ts` | **WIRED (DEFECTIVE)** |
| 05 | `POST` | `/api/v1/auth/login` | `app.api.v1.endpoints.auth.login` | Public / Dev-gated | `authService.ts::loginWithPassword` | `AuditPage.tsx`, `ProfilePage.tsx` | **WIRED** |
| 06 | `POST` | `/api/v1/auth/refresh` | `app.api.v1.endpoints.auth.refresh_access_token` | Public / Dev-gated | `NONE` | `NONE` | **UNWIRED (DEFECT)** |
| 07 | `POST` | `/api/v1/auth/logout` | `app.api.v1.endpoints.auth.logout` | Public / Dev-gated | `authService.ts::logoutSession` | `Sidebar.tsx`, `AuditPage.tsx`, `ProfilePage.tsx` | **WIRED** |
| 08 | `GET` | `/api/v1/auth/me` | `app.api.v1.endpoints.auth.get_me` | Public / Dev-gated | `authService.ts::fetchAuthMe` | `AuditPage.tsx`, `ProfilePage.tsx` | **WIRED** |
| 09 | `POST` | `/api/v1/auth/dev-bootstrap` | `app.api.v1.endpoints.auth.dev_bootstrap_admin` | Public / Dev-gated | `authService.ts::devBootstrapAdmin` | `ProfilePage.tsx` | **WIRED** |
| 10 | `GET` | `/api/v1/auth/users` | `app.api.v1.endpoints.auth.list_users` | Public / Dev-gated | `authService.ts::listUsers` | `ProfilePage.tsx` | **WIRED** |
| 11 | `POST` | `/api/v1/auth/users` | `app.api.v1.endpoints.auth.create_user` | Public / Dev-gated | `authService.ts::createUser` | `ProfilePage.tsx` | **WIRED** |
| 12 | `PATCH` | `/api/v1/auth/users/{user_id}/role` | `app.api.v1.endpoints.auth.update_user_role` | Public / Dev-gated | `authService.ts::updateUserRole` | `ProfilePage.tsx` | **WIRED** |
| 13 | `GET` | `/api/v1/audit/events` | `app.api.v1.endpoints.audit.list_audit_events` | Public / Dev-gated | `auditService.ts::fetchAuditEvents` | `TopBar.tsx`, `AuditPage.tsx`, `DashboardPage.tsx`, `ProjectsPage.tsx` | **WIRED** |
| 14 | `GET` | `/api/v1/audit/verify` | `app.api.v1.endpoints.audit.verify_ledger_integrity` | Public / Dev-gated | `auditService.ts::verifyAuditChain` | `AuditPage.tsx`, `EvidenceReportsPage.tsx` | **WIRED** |
| 15 | `GET` | `/api/v1/projects/{project_id}/traceability` | `app.api.v1.endpoints.audit.get_project_traceability` | Public / Dev-gated | `auditService.ts::fetchProjectTraceability` | `AuditPage.tsx`, `EvidenceReportsPage.tsx`, `TraceabilityPage.tsx` | **WIRED (METRIC_GAP)** |
| 16 | `GET` | `/api/v1/projects/{project_id}/evidence/export` | `app.api.v1.endpoints.audit.export_project_evidence` | Public / Dev-gated | `auditService.ts::downloadEvidencePackage` | `AuditPage.tsx`, `EvidenceReportsPage.tsx` | **WIRED** |
| 17 | `POST` | `/api/v1/projects` | `app.api.v1.endpoints.projects.create_project` | Public / Dev-gated | `analysisService.ts::createProject` | `AnalysisPage.tsx`, `ProjectsPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 18 | `GET` | `/api/v1/projects` | `app.api.v1.endpoints.projects.list_projects` | Public / Dev-gated | `analysisService.ts::listProjects` | All `14` data pages + `TopBar.tsx` | **WIRED** |
| 19 | `GET` | `/api/v1/projects/{project_id}` | `app.api.v1.endpoints.projects.get_project` | Public / Dev-gated | `NONE` | `NONE` | **UNWIRED** |
| 20 | `POST` | `/api/v1/projects/{project_id}/source/upload` | `app.api.v1.endpoints.sources.upload_project_sources` | Public / Dev-gated | `analysisService.ts::uploadProjectSources` | `AnalysisPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 21 | `GET` | `/api/v1/projects/{project_id}/source` | `app.api.v1.endpoints.sources.list_project_sources` | Public / Dev-gated | `analysisService.ts::listProjectSources` | `AnalysisPage.tsx`, `DashboardPage.tsx`, `MigrationPage.tsx`, `ProjectsPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 22 | `GET` | `/api/v1/projects/{project_id}/source/{file_id}` | `app.api.v1.endpoints.sources.get_source_file_content` | Public / Dev-gated | `analysisService.ts::getSourceFileContent` | `AnalysisPage.tsx`, `MigrationPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 23 | `POST` | `/api/v1/projects/{project_id}/analysis` | `app.api.v1.endpoints.analysis.trigger_project_analysis` | Public / Dev-gated | `analysisService.ts::triggerProjectAnalysis` | `AnalysisPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 24 | `GET` | `/api/v1/projects/{project_id}/analysis` | `app.api.v1.endpoints.analysis.get_analysis_overview` | Public / Dev-gated | `analysisService.ts::getAnalysisOverview` | `AnalysisPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 25 | `GET` | `/api/v1/projects/{project_id}/analysis/structure` | `app.api.v1.endpoints.analysis.get_analysis_structure` | Public / Dev-gated | `analysisService.ts::getAnalysisStructure` | `AnalysisPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 26 | `GET` | `/api/v1/projects/{project_id}/analysis/variables` | `app.api.v1.endpoints.analysis.get_analysis_variables` | Public / Dev-gated | `analysisService.ts::getAnalysisVariables` | `AnalysisPage.tsx` | **WIRED** |
| 27 | `GET` | `/api/v1/projects/{project_id}/analysis/dependencies` | `app.api.v1.endpoints.analysis.get_analysis_dependencies` | Public / Dev-gated | `analysisService.ts::getAnalysisDependencies` | `AnalysisPage.tsx` | **WIRED** |
| 28 | `GET` | `/api/v1/projects/{project_id}/analysis/diagnostics` | `app.api.v1.endpoints.analysis.get_analysis_diagnostics` | Public / Dev-gated | `analysisService.ts::getAnalysisDiagnostics` | `AnalysisPage.tsx` | **WIRED** |
| 29 | `POST` | `/api/v1/projects/{project_id}/rules/extract` | `app.api.v1.endpoints.rules.extract_business_rules` | Public / Dev-gated | `rulesService.ts::extractBusinessRules` | `RulesPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 30 | `GET` | `/api/v1/projects/{project_id}/rules` | `app.api.v1.endpoints.rules.list_business_rules` | Public / Dev-gated | `rulesService.ts::listBusinessRules` | `DashboardPage.tsx`, `RulesPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 31 | `GET` | `/api/v1/projects/{project_id}/rules/graph` | `app.api.v1.endpoints.rules.get_business_rule_graph` | Public / Dev-gated | `rulesService.ts::getRuleDependencyGraph` | `RulesPage.tsx` | **WIRED** |
| 32 | `GET` | `/api/v1/projects/{project_id}/rules/extraction-runs` | `app.api.v1.endpoints.rules.list_extraction_runs` | Public / Dev-gated | `rulesService.ts::listRuleExtractionRuns` | `RulesPage.tsx` | **WIRED** |
| 33 | `GET` | `/api/v1/projects/{project_id}/rules/{rule_id}` | `app.api.v1.endpoints.rules.get_business_rule` | Public / Dev-gated | `rulesService.ts::getBusinessRule` | `NONE` | **ORPHAN_WRAPPER** |
| 34 | `GET` | `/api/v1/projects/{project_id}/rules/{rule_id}/source` | `app.api.v1.endpoints.rules.get_business_rule_source_trace` | Public / Dev-gated | `rulesService.ts::getRuleSourceTrace` | `RulesPage.tsx` | **WIRED** |
| 35 | `POST` | `/api/v1/projects/{project_id}/rules/{rule_id}/validate` | `app.api.v1.endpoints.rules.validate_business_rule` | Public / Dev-gated | `rulesService.ts::validateBusinessRule` | `RulesPage.tsx` | **WIRED** |
| 36 | `POST` | `/api/v1/projects/{project_id}/migrations` | `app.api.v1.endpoints.migrations.trigger_migration` | Public / Dev-gated | `migrationService.ts::triggerMigration` | `MigrationPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 37 | `GET` | `/api/v1/projects/{project_id}/migrations` | `app.api.v1.endpoints.migrations.list_project_migrations` | Public / Dev-gated | `migrationService.ts::listProjectMigrations` | `AuditPage.tsx`, `DashboardPage.tsx`, `EvidenceReportsPage.tsx`, `FailureAnalysisPage.tsx`, `MigrationPage.tsx`, `ProjectsPage.tsx`, `SelfHealingPage.tsx`, `MigrationStudioPage.tsx`, `TraceabilityPage.tsx`, `VerificationPage.tsx` | **WIRED** |
| 38 | `GET` | `/api/v1/migrations/{migration_id}` | `app.api.v1.endpoints.migrations.get_migration_detail` | Public / Dev-gated | `migrationService.ts::getMigrationDetail` | `MigrationPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 39 | `GET` | `/api/v1/migrations/{migration_id}/plan` | `app.api.v1.endpoints.migrations.get_migration_plan` | Public / Dev-gated | `migrationService.ts::getMigrationPlan` | `MigrationPage.tsx` | **WIRED** |
| 40 | `GET` | `/api/v1/migrations/{migration_id}/artifacts` | `app.api.v1.endpoints.migrations.list_migration_artifacts` | Public / Dev-gated | `migrationService.ts::listMigrationArtifacts` | `EvidenceReportsPage.tsx`, `MigrationPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 41 | `GET` | `/api/v1/migrations/{migration_id}/artifacts/{artifact_id}` | `app.api.v1.endpoints.migrations.get_migration_artifact_content` | Public / Dev-gated | `migrationService.ts::getMigrationArtifactContent` | `MigrationPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 42 | `GET` | `/api/v1/migrations/{migration_id}/traceability` | `app.api.v1.endpoints.migrations.get_migration_traceability` | Public / Dev-gated | `migrationService.ts::getMigrationTraceability` | `MigrationPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 43 | `GET` | `/api/v1/migrations/{migration_id}/report` | `app.api.v1.endpoints.migrations.get_migration_report` | Public / Dev-gated | `NONE` | `NONE` | **UNWIRED** |
| 44 | `POST` | `/api/v1/migrations/{migration_id}/validate` | `app.api.v1.endpoints.migrations.validate_migration` | Public / Dev-gated | `migrationService.ts::revalidateMigration` | `MigrationPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 45 | `POST` | `/api/v1/migrations/{migration_id}/approve` | `app.api.v1.endpoints.migrations.approve_migration` | Public / Dev-gated | `migrationService.ts::approveMigration` | `MigrationPage.tsx` | **WIRED** |
| 46 | `POST` | `/api/v1/migrations/{migration_id}/reject` | `app.api.v1.endpoints.migrations.reject_migration` | Public / Dev-gated | `migrationService.ts::rejectMigration` | `MigrationPage.tsx` | **WIRED** |
| 47 | `GET` | `/api/v1/verifications/preflight` | `app.api.v1.endpoints.verifications.get_verification_preflight` | Public / Dev-gated | `verificationService.ts::getVerificationPreflight` | `VerificationPage.tsx` | **WIRED** |
| 48 | `POST` | `/api/v1/migrations/{migration_id}/verification` | `app.api.v1.endpoints.verifications.trigger_verification` | Public / Dev-gated | `verificationService.ts::triggerVerification` | `MigrationStudioPage.tsx`, `VerificationPage.tsx` | **WIRED** |
| 49 | `GET` | `/api/v1/migrations/{migration_id}/verification` | `app.api.v1.endpoints.verifications.list_migration_verifications` | Public / Dev-gated | `verificationService.ts::listMigrationVerifications` | `DashboardPage.tsx`, `EvidenceReportsPage.tsx`, `FailureAnalysisPage.tsx`, `ProjectsPage.tsx`, `SelfHealingPage.tsx`, `MigrationStudioPage.tsx`, `VerificationPage.tsx` | **WIRED** |
| 50 | `GET` | `/api/v1/verifications/{verification_id}` | `app.api.v1.endpoints.verifications.get_verification_detail` | Public / Dev-gated | `verificationService.ts::getVerificationDetail` | `VerificationPage.tsx` | **WIRED** |
| 51 | `GET` | `/api/v1/verifications/{verification_id}/tests` | `app.api.v1.endpoints.verifications.list_verification_tests` | Public / Dev-gated | `verificationService.ts::listVerificationTests` | `VerificationPage.tsx` | **WIRED** |
| 52 | `GET` | `/api/v1/verifications/{verification_id}/comparisons` | `app.api.v1.endpoints.verifications.list_verification_comparisons` | Public / Dev-gated | `verificationService.ts::listVerificationComparisons` | `VerificationPage.tsx` | **WIRED** |
| 53 | `GET` | `/api/v1/verifications/{verification_id}/report` | `app.api.v1.endpoints.verifications.get_verification_report` | Public / Dev-gated | `verificationService.ts::getVerificationReport` | `NONE` | **ORPHAN_WRAPPER** |
| 54 | `POST` | `/api/v1/verifications/{verification_id}/rerun` | `app.api.v1.endpoints.verifications.rerun_verification` | Public / Dev-gated | `verificationService.ts::rerunVerification` | `VerificationPage.tsx` | **WIRED** |
| 55 | `GET` | `/api/v1/verifications/{verification_id}/failures` | `app.api.v1.endpoints.verifications.list_verification_failures` | Public / Dev-gated | `verificationService.ts::listVerificationFailures` | `VerificationPage.tsx` | **WIRED** |
| 56 | `POST` | `/api/v1/verifications/{verification_id}/diagnose` | `app.api.v1.endpoints.repairs.diagnose_verification_failures` | Public / Dev-gated | `repairService.ts::diagnoseVerificationFailures` | `FailureAnalysisPage.tsx`, `SelfHealingPage.tsx` | **WIRED** |
| 57 | `GET` | `/api/v1/verifications/{verification_id}/diagnoses` | `app.api.v1.endpoints.repairs.list_verification_diagnoses` | Public / Dev-gated | `repairService.ts::listVerificationDiagnoses` | `FailureAnalysisPage.tsx`, `SelfHealingPage.tsx` | **WIRED** |
| 58 | `GET` | `/api/v1/diagnoses/{diagnosis_id}` | `app.api.v1.endpoints.repairs.get_diagnosis_detail` | Public / Dev-gated | `NONE` | `NONE` | **UNWIRED** |
| 59 | `POST` | `/api/v1/diagnoses/{diagnosis_id}/propose-fix` | `app.api.v1.endpoints.repairs.propose_fix_for_diagnosis` | Public / Dev-gated | `repairService.ts::proposeFixForDiagnosis` | `FailureAnalysisPage.tsx`, `SelfHealingPage.tsx` | **WIRED** |
| 60 | `GET` | `/api/v1/migrations/{migration_id}/repairs` | `app.api.v1.endpoints.repairs.list_migration_repairs` | Public / Dev-gated | `repairService.ts::listMigrationRepairs` | `DashboardPage.tsx`, `SelfHealingPage.tsx` | **WIRED** |
| 61 | `GET` | `/api/v1/repairs/{repair_id}` | `app.api.v1.endpoints.repairs.get_repair_detail` | Public / Dev-gated | `NONE` | `NONE` | **UNWIRED** |
| 62 | `POST` | `/api/v1/repairs/{repair_id}/approve` | `app.api.v1.endpoints.repairs.approve_repair` | Public / Dev-gated | `repairService.ts::approveRepair` | `SelfHealingPage.tsx` | **WIRED** |
| 63 | `POST` | `/api/v1/repairs/{repair_id}/reject` | `app.api.v1.endpoints.repairs.reject_repair` | Public / Dev-gated | `repairService.ts::rejectRepair` | `SelfHealingPage.tsx` | **WIRED** |
| 64 | `POST` | `/api/v1/repairs/{repair_id}/apply` | `app.api.v1.endpoints.repairs.apply_approved_repair` | Public / Dev-gated | `repairService.ts::applyRepair` | `SelfHealingPage.tsx` | **WIRED** |
| 65 | `POST` | `/api/v1/repairs/{repair_id}/validate` | `app.api.v1.endpoints.repairs.validate_applied_repair` | Public / Dev-gated | `repairService.ts::validateRepair` | `SelfHealingPage.tsx` | **WIRED** |
| 66 | `POST` | `/api/v1/repairs/{repair_id}/rollback` | `app.api.v1.endpoints.repairs.rollback_repair` | Public / Dev-gated | `repairService.ts::rollbackRepair` | `SelfHealingPage.tsx` | **WIRED** |
| 67 | `POST` | `/api/v1/projects/{project_id}/dependencies/modernize` | `app.api.v1.endpoints.dependencies.run_project_dependency_modernization` | Public / Dev-gated | `dependencyService.ts::modernizeProjectDependencies` | `DependenciesPage.tsx`, `MigrationStudioPage.tsx` | **WIRED** |
| 68 | `GET` | `/api/v1/projects/{project_id}/dependencies/modernization` | `app.api.v1.endpoints.dependencies.list_project_dependency_modernizations` | Public / Dev-gated | `dependencyService.ts::listProjectDependencyModernizations` | `DependenciesPage.tsx`, `MigrationStudioPage.tsx` | **WIRED (UI_BUG)** |
| 69 | `POST` | `/api/v1/dependencies/{inventory_id}/review` | `app.api.v1.endpoints.dependencies.review_dependency_item` | Public / Dev-gated | `dependencyService.ts::reviewDependencyItem` | `DependenciesPage.tsx` | **WIRED** |

---

## 3. Contract & Integration Defect Analysis

1. **Missing JWT Refresh Interceptor (`POST /api/v1/auth/refresh`)**:
   `frontend/src/services/apiClient.ts` exports `getRefreshToken()` (line `46`), and `auth.py::login` issues rotated refresh tokens. However, `handleResponse()` in `apiClient.ts` never handles HTTP `401` by calling `POST /api/v1/auth/refresh`, so active UI sessions abruptly fail after the `30`-minute JWT access TTL.
2. **Preflight Signature Mismatch (`GET /api/v1/system/info`, `GET /api/v1/health/ready`)**:
   - Working route: `GET /api/v1/verifications/preflight` calls `EnvironmentPreflightService(settings).probe()` or `EnvironmentPreflightService().probe()` cleanly -> returns `sandbox_ready: true`.
   - Broken routes: `health_service.py:108` and `system_info_service.py:28` pass `.probe(cfg)` -> silent `TypeError` -> `docker_daemon_running: false`, `verification_tooling_available: false`.
3. **Dependency Flow Graph Key Mismatch (`GET /dependencies/modernization`)**:
   `adapter_runs[0].dependency_id` equals `"DEP-0001"` while `inventories[0].id` is a UUID (`"a770407e-..."`). `DependencyFlowGraph.tsx` matches on `item.id`, leaving the Java Adapter column empty.
4. **Traceability Coverage Metric Ambiguity (`GET /projects/{project_id}/traceability`)**:
   Returns `rules_with_java_mapping: 1`, `rules_with_test_coverage: 5`, `total_business_rules: 6`, `rule_coverage_pct: 16.67` (`1/6`), causing `/traceability` to headline `16.7%` beside `5 tested / 6 total` (`83.3%`).
