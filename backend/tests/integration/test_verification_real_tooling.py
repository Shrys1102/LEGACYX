"""Genuine End-to-End M5 + M6 Real-Toolchain Container Verification Integration Test.

NEVER uses mocks. Skips cleanly when Docker daemon or sandbox images
('legacyx-cobol-runner:latest' and 'legacyx-java-runner:latest') are unavailable.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_db
from app.equivalence.preflight import EnvironmentPreflightService
from app.main import create_app

_PREFLIGHT = EnvironmentPreflightService().probe()
SAMPLES_DIR = Path(__file__).resolve().parents[3] / "legacy_samples"


def _make_real_tooling_client(tmp_path: Path) -> TestClient:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    settings = Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
        allowed_cobol_extensions=[".cbl", ".cob", ".cobol", ".cpy"],
    )
    app = create_app(settings)

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


@pytest.mark.skipif(
    not _PREFLIGHT.sandbox_ready,
    reason=(
        "Real container verification skipped: "
        f"missing_tools={_PREFLIGHT.missing_tools}, "
        f"docker_daemon={_PREFLIGHT.docker_daemon_running}, "
        f"cobol_image={_PREFLIGHT.cobol_image_available}, "
        f"java_image={_PREFLIGHT.java_image_available}"
    ),
)
def test_real_container_cobol_vs_java_differential_and_m6_repair_cycle(tmp_path: Path) -> None:
    client = _make_real_tooling_client(tmp_path)
    with client:
        # 1. Create & upload genuine COBOL fixture (PAYCALC + PAYREC)
        proj_id = client.post("/api/v1/projects", json={"name": "real-m5-m6-e2e"}).json()["id"]
        paycalc_bytes = (SAMPLES_DIR / "payroll" / "PAYCALC.cbl").read_bytes()
        payrec_bytes = (SAMPLES_DIR / "payroll" / "PAYREC.cpy").read_bytes()

        up = client.post(
            f"/api/v1/projects/{proj_id}/source/upload",
            files=[
                ("files", ("PAYREC.cpy", payrec_bytes, "text/plain")),
                ("files", ("PAYCALC.cbl", paycalc_bytes, "text/plain")),
            ],
        )
        assert up.status_code == 201
        assert client.post(f"/api/v1/projects/{proj_id}/analysis").status_code == 201
        assert client.post(f"/api/v1/projects/{proj_id}/rules/extract", json={"enable_ai": False}).status_code == 201

        # 2. Real isolated Maven compilation inside legacyx-java-runner (Version 1 - Baseline)
        mig_v1_resp = client.post(f"/api/v1/projects/{proj_id}/migrations", json={"enable_ai_planner": False})
        assert mig_v1_resp.status_code == 201
        mig_v1 = mig_v1_resp.json()
        assert mig_v1["version_number"] == 1
        assert mig_v1["compilation_status"] == "COMPILED"
        assert mig_v1["compilation"]["executed_in_sandbox"] is True
        mig_v1_id = mig_v1["migration_id"]
        v1_svc_path = (
            Path(mig_v1["output_dir"])
            / "src" / "main" / "java" / "com" / "legacyx" / "migrated" / "paycalc" / "PaycalcService.java"
        )
        assert v1_svc_path.is_file()
        v1_orig_sha256 = hashlib.sha256(v1_svc_path.read_bytes()).hexdigest()

        # 3. Genuine COBOL vs Java container differential execution on clean v1
        ver_v1_resp = client.post(f"/api/v1/migrations/{mig_v1_id}/verification", json={})
        assert ver_v1_resp.status_code in (200, 201)
        ver_v1 = ver_v1_resp.json()
        assert ver_v1["run_status"] == "VERIFICATION_COMPLETED"
        assert ver_v1["verdict"] in ("VERIFIED_EQUIVALENT", "PASSED_WITH_COVERAGE_GAPS")
        assert ver_v1["cases_executed"] > 0
        assert ver_v1["passed_cases"] == ver_v1["cases_executed"]
        assert ver_v1["failed_cases"] == 0
        assert ver_v1["inconclusive_cases"] == 0
        print(
            f"\n[BASELINE v1] docker={_PREFLIGHT.docker.version} verdict={ver_v1['verdict']} "
            f"cases={ver_v1['cases_executed']} passed={ver_v1['passed_cases']} failed={ver_v1['failed_cases']}"
        )

        # 4. Create Version 2 (preserving v1 untouched on disk) & inject controlled ROUNDED->false defect
        mig_v2_resp = client.post(f"/api/v1/projects/{proj_id}/migrations", json={"enable_ai_planner": False})
        assert mig_v2_resp.status_code == 201
        mig_v2 = mig_v2_resp.json()
        assert mig_v2["version_number"] == 2
        assert mig_v2["compilation_status"] == "COMPILED"
        mig_v2_id = mig_v2["migration_id"]

        v2_svc_path = (
            Path(mig_v2["output_dir"])
            / "src" / "main" / "java" / "com" / "legacyx" / "migrated" / "paycalc" / "PaycalcService.java"
        )
        assert v2_svc_path.is_file()
        orig_java = v2_svc_path.read_text(encoding="utf-8")
        # Inject defect on overtime pay rounding flag while leaving v1 untouched
        target_line_marker = "state.wsOvertimePay = CobolDecimal.assign("
        assert target_line_marker in orig_java
        mutated_lines: list[str] = []
        injected = False
        for line in orig_java.splitlines():
            if not injected and target_line_marker in line and ", true, null);" in line:
                mutated_lines.append(line.replace(", true, null);", ", false, null);", 1))
                injected = True
            else:
                mutated_lines.append(line)
        assert injected, "Expected ROUNDED=true flag on wsOvertimePay statement."
        v2_svc_path.write_text("\n".join(mutated_lines) + ("\n" if orig_java.endswith("\n") else ""), encoding="utf-8")
        v2_mutated_sha256 = hashlib.sha256(v2_svc_path.read_bytes()).hexdigest()
        # Confirm v1 remains 100% immutable
        assert hashlib.sha256(v1_svc_path.read_bytes()).hexdigest() == v1_orig_sha256

        # 5. Real M5 differential verification on mutated v2 MUST detect genuine rounding mismatch
        ver_fail_resp = client.post(f"/api/v1/migrations/{mig_v2_id}/verification", json={})
        assert ver_fail_resp.status_code in (200, 201)
        ver_fail = ver_fail_resp.json()
        assert ver_fail["cases_executed"] > 0
        assert ver_fail["failed_cases"] >= 1, (
            "Injected Java ROUNDED defect was not detected by generated test vectors!"
        )
        assert ver_fail["verdict"] == "FAILED_EQUIVALENCE"
        print(
            f"[MUTATED v2] cases={ver_fail['cases_executed']} passed={ver_fail['passed_cases']} "
            f"failed={ver_fail['failed_cases']} verdict={ver_fail['verdict']}"
        )

        # 6. M6 Phase 1 & 2: Structured Failure Analysis & RCA from real execution evidence
        diags_resp = client.post(
            f"/api/v1/verifications/{ver_fail['verification_id']}/diagnose",
            json={"enable_ai_rca": False},
        )
        assert diags_resp.status_code in (200, 201)
        diags = diags_resp.json()
        assert len(diags) == ver_fail["failed_cases"]
        rounding_diag = next((d for d in diags if d["failure_category"] == "ROUNDING_MISMATCH"), None)
        assert rounding_diag is not None, f"Expected ROUNDING_MISMATCH diagnosis, got {[d['failure_category'] for d in diags]}"
        assert rounding_diag["diagnosis_status"] == "DIAGNOSIS_COMPLETE"
        assert rounding_diag["cobol_source_refs"]
        assert rounding_diag["java_traceability_refs"]
        assert rounding_diag["analysis"]["comparison_differences"]
        print(
            f"[M6 DIAGNOSIS] id={rounding_diag['diagnosis_id']} test={rounding_diag['test_code']} "
            f"category={rounding_diag['failure_category']} "
            f"cobol_out={rounding_diag['original_output']!r} java_out={rounding_diag['generated_output']!r} "
            f"diff={rounding_diag['analysis']['comparison_differences'][0]}"
        )

        # 7. M6 Phase 3: Safe Unified Diff Proposal + Human Approval Gate Enforcement
        prop_resp = client.post(f"/api/v1/diagnoses/{rounding_diag['diagnosis_id']}/propose-fix", json={})
        assert prop_resp.status_code == 201
        prop = prop_resp.json()
        assert prop["status"] == "PATCH_PROPOSED"
        assert prop["patches"][0]["patch_applicable"] is True
        assert prop["patches"][0]["static_validation_passed"] is True
        assert ", false, null);" in prop["patches"][0]["unified_diff"]
        assert ", true, null);" in prop["patches"][0]["unified_diff"]
        print(f"[M6 PATCH] repair_id={prop['repair_id']} diff:\n{prop['patches'][0]['unified_diff']}")

        # Gate check: applying before approval MUST fail with 409 Conflict
        blocked_apply = client.post(f"/api/v1/repairs/{prop['repair_id']}/apply")
        assert blocked_apply.status_code == 409

        # 8. Human Approval -> Immutable v3 Compilation -> Genuine Docker M5 Regression Validation
        app_resp = client.post(
            f"/api/v1/repairs/{prop['repair_id']}/approve",
            json={"reviewer": "qa-lead", "comment": "Approved ROUNDED=HALF_UP restoration."},
        )
        assert app_resp.status_code == 200
        assert app_resp.json()["status"] == "APPROVED"

        apply_resp = client.post(f"/api/v1/repairs/{prop['repair_id']}/apply")
        assert apply_resp.status_code == 200
        applied = apply_resp.json()
        assert applied["status"] == "PATCH_APPLIED"
        assert applied["applied_migration_run_id"] not in (None, mig_v1_id, mig_v2_id)
        assert applied["executions"][0]["compilation_status"] == "COMPILED"

        # Confirm v1 and v2 remained completely unmodified on disk after v3 creation
        assert hashlib.sha256(v1_svc_path.read_bytes()).hexdigest() == v1_orig_sha256
        assert hashlib.sha256(v2_svc_path.read_bytes()).hexdigest() == v2_mutated_sha256

        # Genuine Docker regression run on repaired v3
        reg_resp = client.post(f"/api/v1/repairs/{prop['repair_id']}/validate")
        assert reg_resp.status_code == 200
        reg = reg_resp.json()
        assert reg["status"] == "REGRESSION_PASSED"
        assert len(reg["regressions"]) >= 1
        latest_reg = reg["regressions"][0]
        assert latest_reg["correction_verified"] is True
        assert latest_reg["delta"]["previous_failed"] >= 1
        assert latest_reg["delta"]["new_passed"] > 0
        assert latest_reg["delta"]["new_failed"] == 0
        assert latest_reg["delta"]["new_inconclusive"] == 0
        assert latest_reg["delta"]["new_verdict"] in ("VERIFIED_EQUIVALENT", "PASSED_WITH_COVERAGE_GAPS")

        repaired_ver = client.get(f"/api/v1/verifications/{latest_reg['new_verification_id']}").json()
        print(
            f"[M6 REGRESSION v3] status={reg['status']} new_mig_id={applied['applied_migration_run_id']} "
            f"cases={repaired_ver['cases_executed']} passed={repaired_ver['passed_cases']} "
            f"failed={repaired_ver['failed_cases']} match_pct={repaired_ver['match_percentage']} "
            f"summary={latest_reg['delta']['summary']}"
        )
