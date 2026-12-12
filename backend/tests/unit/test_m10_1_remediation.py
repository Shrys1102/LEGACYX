"""M10.1 Regression Tests for P0.1 Docker telemetry, P1.1 Java condition diagnostics, and P1.2 Audit concurrency."""

from __future__ import annotations

import hashlib
import inspect
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.analyzer.ir_schemas import ExpressionIR
from app.analyzer.orchestrator import ProjectSourceInput, analyze_cobol_project
from app.audit.ledger import record_audit_event, verify_audit_chain
from app.business_rules.orchestrator import run_rule_extraction
from app.core.config import Settings
from app.db.base import Base
from app.equivalence.comparator import ComparisonItem, TestComparisonVerdict as VerdictModel
from app.equivalence.preflight import EnvironmentCapabilityReport, EnvironmentPreflightService, ToolProbeResult
from app.equivalence.report import EquivalenceReportGenerator
from app.equivalence.runners import SandboxExecutionResult
from app.ingestion.format_detector import detect_cobol_format
from app.ingestion.service import classify_cobol_source
from app.main import create_app
from app.migration.compiler import CompilationService
from app.migration.java_generator import JavaCodeGenerator
from app.migration.orchestrator import run_migration_pipeline
from app.models.entities import AuditEvent
from app.services.health_service import get_readiness_status
from app.services.system_info_service import get_system_info
from app.testing.generator import GeneratedTestCase, GeneratedTestSuite


# ---------------------------------------------------------------------------
# P0.1 — Docker Telemetry & Preflight Method Contract Tests
# ---------------------------------------------------------------------------

def test_p0_1_preflight_signature_contract() -> None:
    init_sig = inspect.signature(EnvironmentPreflightService.__init__)
    probe_sig = inspect.signature(EnvironmentPreflightService.probe)
    assert list(init_sig.parameters.keys()) == ["self", "settings"]
    assert list(probe_sig.parameters.keys()) == ["self"]

    custom_cfg = Settings(app_env="test", docker_cobol_image="custom-cobol:1", docker_java_image="custom-java:1")
    svc = EnvironmentPreflightService(custom_cfg)
    assert svc.settings.docker_cobol_image == "custom-cobol:1"
    assert svc.settings.docker_java_image == "custom-java:1"


def test_p0_1_health_ready_and_system_info_reflect_actual_docker_availability(monkeypatch, tmp_path: Path) -> None:
    cfg = Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
        docker_cobol_image="legacyx-cobol-runner:test",
        docker_java_image="legacyx-java-runner:test",
    )
    ok_tool = ToolProbeResult(tool="docker", available=True, path="/usr/bin/docker", detail="ok")
    seen_settings: list[Settings] = []

    def _fake_probe(self: EnvironmentPreflightService) -> EnvironmentCapabilityReport:
        seen_settings.append(self.settings)
        return EnvironmentCapabilityReport(
            overall_status="TOOLING_AVAILABLE",
            sandbox_ready=True,
            os_platform="test-os",
            java=ok_tool,
            javac=ok_tool,
            maven=ok_tool,
            gnucobol=ok_tool,
            docker=ok_tool,
            docker_daemon_running=True,
            docker_daemon_detail="Docker daemon reachable (Server 27.0)",
            cobol_image_available=True,
            java_image_available=True,
            python=ok_tool,
        )

    monkeypatch.setattr(EnvironmentPreflightService, "probe", _fake_probe)

    readiness = get_readiness_status(cfg)
    assert readiness.verification_tooling_available is True

    sys_info = get_system_info(cfg)
    assert sys_info.tooling.docker_daemon_running is True
    assert sys_info.tooling.cobol_runner_available is True
    assert sys_info.tooling.java_runner_available is True
    assert sys_info.tooling.verification_tooling_available is True

    app = create_app(cfg)
    with TestClient(app) as client:
        resp = client.get("/api/v1/system/info")
        assert resp.status_code == 200
        tooling = resp.json()["tooling"]
        assert tooling["docker_daemon_running"] is True
        assert tooling["cobol_runner_available"] is True
        assert tooling["java_runner_available"] is True
        assert tooling["verification_tooling_available"] is True

    assert len(seen_settings) == 3
    assert all(s.docker_cobol_image == "legacyx-cobol-runner:test" for s in seen_settings)


def test_p0_1_preflight_error_degrades_safely_without_crashing(monkeypatch, tmp_path: Path) -> None:
    cfg = Settings(
        app_env="test",
        database_url=None,
        upload_storage_dir=tmp_path / "uploads",
        generated_storage_dir=tmp_path / "generated",
    )

    def _boom(self: EnvironmentPreflightService) -> EnvironmentCapabilityReport:
        raise RuntimeError("Simulated docker daemon failure")

    monkeypatch.setattr(EnvironmentPreflightService, "probe", _boom)

    readiness = get_readiness_status(cfg)
    assert readiness.verification_tooling_available is False

    sys_info = get_system_info(cfg)
    assert sys_info.tooling.docker_daemon_running is False
    assert sys_info.tooling.cobol_runner_available is False
    assert sys_info.tooling.java_runner_available is False
    assert sys_info.tooling.verification_tooling_available is False


# ---------------------------------------------------------------------------
# P1.1 — Java Generator Condition Translation & Unsupported Diagnostics Tests
# ---------------------------------------------------------------------------

def test_p1_1_recognized_conditions_preserve_translation() -> None:
    gen = JavaCodeGenerator()
    expr_cmp, diags_cmp = gen._translate_condition_with_diagnostics(
        "WS-HOURS GREATER THAN OR EQUAL TO 40",
        {},
        {},
        {},
    )
    assert diags_cmp == []
    assert "compareTo" in expr_cmp and ">= 0" in expr_cmp

    expr_compound, diags_compound = gen._translate_condition_with_diagnostics(
        'WS-A > 10 AND (ACTIVE-ACCT OR WS-FLAG = "Y")',
        {},
        {},
        {"ACTIVE-ACCT": "ActiveAcct"},
    )
    assert diags_compound == []
    assert "&&" in expr_compound and "||" in expr_compound and "state.isActiveAcct()" in expr_compound

    expr_not, diags_not = gen._translate_condition_with_diagnostics(
        'NOT WS-STATUS = "X AND Y"',
        {},
        {},
        {},
    )
    assert diags_not == []
    assert expr_not.startswith("!(")


def test_p1_1_unrecognized_conditions_never_emit_true_and_mark_review() -> None:
    gen = JavaCodeGenerator()
    for bad_cond in ("WS-AMT IS POSITIVE", "WS-NUM >", "WS-A > 1 AND", "NOT   ", "", None):
        expr, diags = gen._translate_condition_with_diagnostics(bad_cond, {}, {}, {})
        assert len(diags) >= 1
        assert "true /* REVIEW_CONDITION" not in expr
        assert "CobolDecimal.unsupportedCondition(" in expr


def test_p1_1_pipeline_and_equivalence_downgrade_unrecognized_condition(tmp_path: Path) -> None:
    project_id = uuid.uuid4()
    cobol_src = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. CONDTEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-CODE PIC X(04) VALUE "ABCD".
       01 WS-AMT  PIC 9(05)V99 VALUE 10.00.
       PROCEDURE DIVISION.
       MAIN-PARA.
           IF WS-AMT > 0
               DISPLAY "OK"
           END-IF.
           STOP RUN.
"""
    sha = hashlib.sha256(cobol_src.encode()).hexdigest()
    fmt = detect_cobol_format(cobol_src, "auto").source_format
    cls, is_main, _ = classify_cobol_source("CONDTEST.cbl", cobol_src)
    analysis = analyze_cobol_project(
        sources=[ProjectSourceInput("CONDTEST.cbl", cls, is_main, fmt, sha, cobol_src)]
    )

    # Inject an unrecognized IF condition expression inside a SUPPORTED tier program IR
    unit = analysis.program_irs[0]
    stmt = unit.paragraphs[0].statements[0]
    stmt.condition = ExpressionIR(raw_text="WS-AMT IS POSITIVE")

    rules_bundle = run_rule_extraction(
        project_id=project_id,
        analysis_bundle=analysis,
        source_texts_by_file={"CONDTEST.cbl": cobol_src},
        source_hashes={"CONDTEST.cbl": sha},
        enable_ai_interpretation=False,
    )

    mig_id = uuid.uuid4()
    res = run_migration_pipeline(
        migration_id=mig_id,
        project_id=project_id,
        analysis_bundle=analysis,
        rules=rules_bundle.rules,
        output_root=tmp_path / "generated",
        version_tag="v1",
        enable_ai_planner=False,
        compilation_service=CompilationService(docker_path_override=""),
    )

    svc = next(f for f in res.generation.files if f.relative_path.endswith("CondtestService.java"))
    assert "true /* REVIEW_CONDITION" not in svc.content
    assert "CobolDecimal.unsupportedCondition(" in svc.content
    assert "LEGACYX_REVIEW_REQUIRED:" in svc.content

    rt = next(f for f in res.generation.files if f.relative_path.endswith("CobolDecimal.java"))
    assert "public static boolean unsupportedCondition(String detail)" in rt.content

    assert res.generation.unsupported_count >= 1
    assert res.generation.requires_review is True
    assert res.report.requires_review is True
    assert res.report.approval_status == "REQUIRES_REVIEW"
    assert res.report.unsupported_constructs_count >= 1
    assert any("Unsupported condition" in w for w in res.report.review_reasons)

    # Validator surfaces explicit warning for review
    assert any(d.code == "UNSUPPORTED_CONDITION_REVIEW_REQUIRED" for d in res.validation.diagnostics)

    # Traceability row flagged as UNSUPPORTED_STUB + REQUIRES_REVIEW
    if_trace = next(t for t in res.generation.traceability if t.ir_node_id == stmt.id)
    assert if_trace.transformation_method == "UNSUPPORTED_STUB"
    assert if_trace.validation_status == "REQUIRES_REVIEW"

    # Even if 3+ differential cases match 100% with 100% rule coverage, equivalence CANNOT report VERIFIED_EQUIVALENT
    cases = [
        GeneratedTestCase(
            test_id=f"TC-{i:04d}",
            program_id="CONDTEST",
            title=f"Case {i}",
            category="NORMAL",
            generation_method="DETERMINISTIC_IR",
            related_rule_ids=[r.rule_code for r in rules_bundle.rules],
        )
        for i in range(1, 4)
    ]
    suite = GeneratedTestSuite(
        suite_name="Test Suite",
        migration_id=str(mig_id),
        project_id=str(project_id),
        cases=cases,
        covered_categories=["NORMAL"],
        covered_rule_ids=[r.rule_code for r in rules_bundle.rules],
        uncovered_rule_ids=[],
    )
    c_runs = [SandboxExecutionResult(runtime_target="COBOL", test_id=c.test_id, program_id="CONDTEST", status="COMPLETED", executed_in_sandbox=True, docker_image="c", exit_code=0) for c in cases]
    j_runs = [SandboxExecutionResult(runtime_target="JAVA", test_id=c.test_id, program_id="CONDTEST", status="COMPLETED", executed_in_sandbox=True, docker_image="j", exit_code=0) for c in cases]
    verdicts = [VerdictModel(test_id=c.test_id, program_id="CONDTEST", outcome="EQUIVALENT", comparisons=[ComparisonItem(comparison_type="EXIT_CODE", field_or_channel="process_exit_code", comparison_policy="STRICT_INTEGER_EQUALITY", expected_result="0", actual_result="0", passed=True)], summary="ok") for c in cases]

    eq_report = EquivalenceReportGenerator().build_report(
        verification_id=str(uuid.uuid4()),
        project_id=str(project_id),
        migration_id=str(mig_id),
        version_tag="v1",
        analysis_bundle=analysis,
        migration_ir=res.migration_ir,
        generated_hashes={f.relative_path: f.sha256 for f in res.generation.files},
        test_suite_id=str(uuid.uuid4()),
        suite=suite,
        cases=cases,
        cobol_runs=c_runs,
        java_runs=j_runs,
        verdicts=verdicts,
        diagnoses=[],
        migration_traceability=res.generation.traceability,
        preflight=None,
    )
    assert eq_report.verdict == "PASSED_WITH_COVERAGE_GAPS"
    assert eq_report.claim_scope == "SUPPORTED_SUBSET_EQUIVALENCE"
    assert any("UNSUPPORTED_STUB" in area for area in eq_report.untested_areas)


# ---------------------------------------------------------------------------
# P1.2 — Audit Ledger Concurrency & Locking Tests
# ---------------------------------------------------------------------------

def test_p1_2_concurrent_audit_writers_preserve_hash_chain(tmp_path: Path) -> None:
    db_file = tmp_path / "concurrent_audit.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    workers = 8
    writes_per_worker = 5
    barrier = threading.Barrier(workers)

    def _worker(worker_idx: int) -> list[int]:
        seqs: list[int] = []
        barrier.wait(timeout=10)
        for step in range(writes_per_worker):
            with SessionLocal() as db:
                ev = record_audit_event(
                    db,
                    event_type="CONCURRENT_TEST_EVENT",
                    entity_type="test_entity",
                    entity_id=f"w{worker_idx}-s{step}",
                    payload={"worker": worker_idx, "step": step},
                )
                db.commit()
                seqs.append(ev.sequence_number)
        return seqs

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_worker, range(workers)))

    all_seqs = sorted(s for batch in results for s in batch)
    assert len(all_seqs) == workers * writes_per_worker
    assert all_seqs == list(range(1, workers * writes_per_worker + 1))

    with SessionLocal() as db:
        rows = list(db.scalars(select(AuditEvent).order_by(AuditEvent.sequence_number.asc())).all())
        assert [r.sequence_number for r in rows] == list(range(1, workers * writes_per_worker + 1))
        check = verify_audit_chain(db)
        assert check.valid is True
        assert check.status == "VERIFIED"
        assert check.verified_events == workers * writes_per_worker
        assert check.tampered_event_ids == []
        assert check.broken_link_event_ids == []
        assert check.missing_sequence_numbers == []


def test_p1_2_postgresql_dialect_executes_pg_advisory_xact_lock() -> None:
    sql_log: list[str] = []
    mock_db = MagicMock()
    mock_db.get_bind.return_value = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    mock_db.in_transaction.return_value = True

    def _exec(stmt, params=None):
        sql_log.append(str(stmt))
        return MagicMock()

    def _scalar(stmt):
        sql_log.append(str(stmt))
        return None

    mock_db.execute.side_effect = _exec
    mock_db.scalar.side_effect = _scalar

    ev = record_audit_event(
        mock_db,
        event_type="PG_LOCK_CHECK",
        entity_type="audit_test",
        entity_id="pg-1",
    )
    assert ev.sequence_number == 1
    assert len(sql_log) >= 2
    assert "pg_advisory_xact_lock" in sql_log[0]
    assert "audit_events" in sql_log[1]
